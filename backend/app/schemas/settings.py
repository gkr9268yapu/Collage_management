from app.schemas.common import OutModel


class SettingOut(OutModel):
    key: str
    value: str
    description: str | None
