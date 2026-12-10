import logging
import os

import folder_paths


log = logging.getLogger(__name__)


def _resolve_text_output_path(filename_prefix: str, extension: str) -> tuple[str, str]:
    full_output_folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
        filename_prefix,
        folder_paths.get_output_directory(),
        1,
        1,
    )
    os.makedirs(full_output_folder, exist_ok=True)

    output_filename = f"{filename}_{counter:05d}.{extension}"
    output_path = os.path.join(full_output_folder, output_filename)
    relative_path = os.path.join(subfolder, output_filename) if subfolder else output_filename
    return output_path, relative_path.replace("\\", "/")


class GAPTextExporter:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"multiline": True, "default": ""}),
                "filename_prefix": ("STRING", {"default": "Geekatplay/VideoEditorSuite/text_output"}),
                "extension": (["txt", "md", "json"], {"default": "txt"}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("file_path", "relative_path")
    FUNCTION = "export_text"
    OUTPUT_NODE = True
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    def export_text(self, text, filename_prefix, extension):
        output_path, relative_path = _resolve_text_output_path(str(filename_prefix or "Geekatplay/VideoEditorSuite/text_output"), str(extension or "txt"))
        text_value = str(text or "")
        with open(output_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text_value)
        preview = text_value.replace("\n", " ")[:200]
        log.info("[SmartTimeline] Text export wrote %s | preview=%s", relative_path, preview)
        return output_path, relative_path