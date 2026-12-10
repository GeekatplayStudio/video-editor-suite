class GAPIntAffine:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "multiplier": ("INT", {"default": 1, "min": -100000, "max": 100000, "step": 1}),
                "offset": ("INT", {"default": 0, "min": -100000, "max": 100000, "step": 1}),
            },
            "optional": {
                "a": ("INT", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("INT",)
    RETURN_NAMES = ("INT",)
    FUNCTION = "apply"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    def apply(self, multiplier, offset, a=None):
        base_value = int(a or 0)
        return (int(base_value * int(multiplier) + int(offset)),)