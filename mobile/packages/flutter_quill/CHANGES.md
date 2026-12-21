# flutter_quill 11.6.0, changed for MIT College App
MIT licence, see LICENSE. Original: https://github.com/singerdmx/flutter-quill
Only the library itself is here (no examples, docs or tests). Search for "MIT College App" to find the changes:
- `lib/src/editor/widgets/text/indented_text.dart` (new) and `text_line.dart`: "first-line" and "hanging" indents.
- `lib/src/document/attribute.dart`: the two settings; `nodes/line.dart`: an empty line has its own paragraph settings.
- `lib/src/editor/widgets/text/script_letters.dart` (new): raised and lowered letters as normal text.
- `lib/src/rules/insert.dart`: Enter on an empty line leaves a list, but keeps spacing and indents.
- `lib/src/controller/quill_controller.dart`: `emptyLineStyle`, the text style of an empty paragraph.
