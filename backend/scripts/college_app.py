"""Prepare the Flutter app for one college (used by build_college.ps1 in the project folder).

    .\\.venv\\Scripts\\python.exe -m scripts.college_app ..\\colleges\\mit\\college.json [--release]

Writes, from the college's college.json:
  mobile/college/defines.json        name, short name, colour, server address (for --dart-define-from-file)
  mobile/android/college.properties  the app's Play Store ID and the name under the icon
  mobile/android/app/src/main/res/mipmap-*/ic_launcher.png   the icon, made from the logo
                                     (no logo: the standard icon is put back); also mobile/web/favicon.png, icons/
  mobile/assets/college/header_logo.png      the logo at the top of the home screen (header_logo;
                                     none = the short name as text)
  mobile/assets/college/login_photo.jpg, login_logo.png      the top of the login page (portal.photo and
                                     portal.logo_light; none = the college colour, the short name as text)
  mobile/android/app/google-services.json   the college's Firebase file, for push notifications
                                     (colleges/<code>/google-services.json; none = no notifications)

A release (--release) also needs: an https:// server address, the college's privacy_email, and the
college's signing key, made once with  .\\make_signing_key.ps1 <code>  and kept OUTSIDE the project in
%USERPROFILE%\\college-keys\\<code>\\ (or the folder in the MIT_KEYS_DIR environment variable).
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from app.core.college import CollegeConfig, ConfigError, load_config

PROJECT = Path(__file__).resolve().parents[2]
MOBILE = PROJECT / "mobile"
KEYS_DIR = Path(os.environ.get("MIT_KEYS_DIR") or Path.home() / "college-keys")
ICON_SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
# the web app: browser tab, iPhone / Android home screen
WEB_ICON_SIZES = {"favicon.png": 48, "icons/Icon-192.png": 192, "icons/Icon-512.png": 512,
                  "icons/Icon-maskable-192.png": 192, "icons/Icon-maskable-512.png": 512}


class BuildError(Exception):
    pass


def _properties_value(text: str) -> str:
    """Java .properties files are read as Latin-1: write other letters as \\uXXXX."""
    return "".join(c if 32 <= ord(c) < 127 else f"\\u{ord(c):04x}" for c in text).replace("=", "\\=")


def _icon_picture(logo: Path):
    """The logo as a square picture for icons."""
    from PIL import Image
    try:
        image = Image.open(logo).convert("RGBA")
    except OSError:
        raise BuildError(f"{logo.name} is not a readable PNG picture") from None
    w, h = image.size
    if min(w, h) < 512:
        raise BuildError(f"{logo.name} is {w}x{h}; the logo must be at least 512x512 pixels")
    if w != h:  # in the middle of a white square, with a margin so a round icon doesn't cut the ends off
        side = round(max(w, h) * 1.3)
        square = Image.new("RGBA", (side, side), (255, 255, 255, 255))
        square.paste(image, ((side - w) // 2, (side - h) // 2), image)
        image = square
    return image


def write_web_icons(logo: Path | None, web: Path, backup: Path) -> None:
    """The same icon for the web app; the standard ones are kept once and put back without a logo."""
    if not web.exists():
        return
    for name in WEB_ICON_SIZES:
        if (web / name).exists() and not (backup / name).exists():
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(web / name, backup / name)
    if logo is None:
        for name in WEB_ICON_SIZES:
            if (backup / name).exists():
                shutil.copy2(backup / name, web / name)
        return
    from PIL import Image
    picture = _icon_picture(logo)
    image = Image.new("RGBA", picture.size, (255, 255, 255, 255))
    image.alpha_composite(picture)  # an iPhone paints see-through parts of an icon black
    for name, size in WEB_ICON_SIZES.items():
        (web / name).parent.mkdir(parents=True, exist_ok=True)
        image.resize((size, size), Image.Resampling.LANCZOS).convert("RGB").save(web / name)


def write_icons(logo: Path | None, res: Path, backup: Path) -> str:
    if not backup.exists():  # keep the standard icon once, to put it back for colleges without a logo
        for density in ICON_SIZES:
            src = res / f"mipmap-{density}" / "ic_launcher.png"
            if src.exists():
                (backup / f"mipmap-{density}").mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, backup / f"mipmap-{density}" / "ic_launcher.png")
    if logo is None:
        for density in ICON_SIZES:
            src = backup / f"mipmap-{density}" / "ic_launcher.png"
            if src.exists():
                shutil.copy2(src, res / f"mipmap-{density}" / "ic_launcher.png")
        return "standard icon (no logo in college.json)"

    from PIL import Image
    image = _icon_picture(logo)
    for density, size in ICON_SIZES.items():
        folder = res / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        image.resize((size, size), Image.Resampling.LANCZOS).save(folder / "ic_launcher.png")
    return f"icon made from {logo.name}"


HEADER_LOGO_HEIGHT = 300


def copy_header_logo(source: Path | None, target: Path) -> tuple[str, bool]:
    """Copies the home-screen logo into the app (or removes another college's). Returns (what, has_logo)."""
    if source is None:
        target.unlink(missing_ok=True)
        return "header: short name as text (no header_logo in college.json)", False
    from PIL import Image
    try:
        with Image.open(source) as image:
            image.verify()
            w, h = image.size
    except OSError:
        raise BuildError(f"{source.name} is not a readable PNG picture") from None
    if h < 64:
        raise BuildError(f"{source.name} is {w}x{h}; the header logo must be at least 64 pixels high")
    target.parent.mkdir(parents=True, exist_ok=True)
    if h <= HEADER_LOGO_HEIGHT:
        shutil.copy2(source, target)
    else:  # shown about 40 px high: a smaller copy keeps the app small (see-through parts stay see-through)
        with Image.open(source) as image:
            small = image.convert("RGBA").resize((round(w * HEADER_LOGO_HEIGHT / h), HEADER_LOGO_HEIGHT),
                                                 Image.Resampling.LANCZOS)
            small.save(target, optimize=True)
    return f"header logo {source.name}", True


LOGIN_PHOTO_WIDTH = 1300  # sharp on a phone, and small in the app


def copy_login_pictures(photo: Path | None, logo: Path | None, assets: Path) -> tuple[bool, bool]:
    """The campus photo and the light logo of the login page, smaller (or removes another college's)."""
    from PIL import Image, ImageOps
    assets.mkdir(parents=True, exist_ok=True)
    for source, name in ((photo, "login_photo.jpg"), (logo, "login_logo.png")):
        target = assets / name
        if source is None:
            target.unlink(missing_ok=True)
            continue
        try:
            with Image.open(source) as image:
                if source is photo:
                    image = ImageOps.exif_transpose(image).convert("RGB")  # as the camera held it, without its data
                    image.thumbnail((LOGIN_PHOTO_WIDTH, LOGIN_PHOTO_WIDTH), Image.Resampling.LANCZOS)
                    image.save(target, quality=82, optimize=True, progressive=True)
                else:
                    image = image.convert("RGBA")
                    image.thumbnail((image.width, HEADER_LOGO_HEIGHT), Image.Resampling.LANCZOS)
                    image.save(target, optimize=True)
        except OSError:
            raise BuildError(f"{source.name} is not a readable picture") from None
    return photo is not None, logo is not None


def copy_firebase_file(source: Path, target: Path, app_id: str) -> str:
    if not source.exists():
        target.unlink(missing_ok=True)  # don't build with another college's Firebase file
        return "no push notifications (no google-services.json in the college's folder)"
    try:
        data = json.loads(source.read_text("utf-8"))
        names = [c["client_info"]["android_client_info"]["package_name"] for c in data["client"]]
    except (ValueError, KeyError, TypeError):
        raise BuildError("google-services.json is not a Firebase Android config file; download it again") from None
    if app_id not in names:
        raise BuildError(f"google-services.json is for {', '.join(names)}, not for this app ({app_id}).\n"
                         f"In Firebase, add an Android app with the package name {app_id} and download its file.")
    shutil.copy2(source, target)
    return f"push notifications on (Firebase project {data.get('project_info', {}).get('project_id', '?')})"


def signing_file(folder: Path) -> Path:
    """The college's key.properties (written by make_signing_key.ps1; never inside the project)."""
    return KEYS_DIR / folder.name / "key.properties"


def prepare(config: CollegeConfig, folder: Path, mobile: Path, release: bool) -> list[str]:
    address = config.server.api_address
    c = config.college
    signing = ""
    if release:
        if not address.startswith("https://"):
            raise BuildError(f"A release app needs an https:// server address; college.json has {address}.\n"
                             "Put the college's real https address under server.api_address (see docs/DEPLOYMENT.md).")
        if not c.privacy_email:
            raise BuildError("A release app needs the college's privacy contact: add \"privacy_email\" under \"college\" "
                             "in college.json (the college's own email; it is shown on the privacy page).")
        key = signing_file(folder)
        if not key.exists():
            raise BuildError(f"No signing key for this college yet ({key}).\n"
                             f"Make it once with:  .\\make_signing_key.ps1 {folder.name}   (see docs/STORE_CHECKLIST.md)")
        signing = f"keyProperties={key.resolve().as_posix()}\n"
    header, has_header = copy_header_logo(folder / c.header_logo if c.header_logo else None,
                                          mobile / "assets" / "college" / "header_logo.png")
    p = config.portal
    has_photo, has_logo = copy_login_pictures(folder / p.photo if p.photo else None,
                                              folder / p.logo_light if p.logo_light else None,
                                              mobile / "assets" / "college")
    defines = {"API_BASE_URL": address, "COLLEGE_NAME": c.name, "COLLEGE_SHORT_NAME": c.short_name,
               "COLLEGE_COLOR": c.color, "HAS_HEADER_LOGO": "true" if has_header else "false",
               "COLLEGE_FULL_NAME": p.full_name or c.name, "COLLEGE_MOTTO": p.motto or "",
               "HAS_LOGIN_PHOTO": "true" if has_photo else "false", "HAS_LOGIN_LOGO": "true" if has_logo else "false"}
    (mobile / "college").mkdir(exist_ok=True)
    (mobile / "college" / "defines.json").write_text(json.dumps(defines, indent=2, ensure_ascii=False), "utf-8")
    (mobile / "android" / "college.properties").write_text(
        "# Made by build_college.ps1 from college.json; don't edit by hand.\n"
        f"appId={c.app_id}\nappName={_properties_value(c.name)}\n{signing}", encoding="ascii")
    push = copy_firebase_file(folder / "google-services.json", mobile / "android" / "app" / "google-services.json",
                              c.app_id)
    icon = write_icons(folder / c.logo if c.logo else None, mobile / "android" / "app" / "src" / "main" / "res",
                       mobile / "android" / "standard-icon")
    write_web_icons(folder / c.logo if c.logo else None, mobile / "web", mobile / "android" / "standard-icon" / "web")
    done = [f"name {c.name} ({c.short_name}), colour {c.color}", f"app ID {c.app_id}", f"server {address}", icon,
            header, push]
    if release:
        done.append(f"signed with the college's key ({signing_file(folder).parent})")
    done.append("login page: " + (f"photo {p.photo}" if has_photo else "the college colour (no photo in college.json)"))
    return done


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the app for one college.")
    parser.add_argument("config")
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    try:
        config, folder = load_config(args.config)
        done = prepare(config, folder, MOBILE, args.release)
    except (ConfigError, BuildError) as e:
        sys.exit(f"\n{e}\n\nNothing was built.")
    print("App prepared for this college:")
    for line in done:
        print(f"  - {line}")


if __name__ == "__main__":
    main()
