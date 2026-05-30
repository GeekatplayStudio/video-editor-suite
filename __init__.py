from .ltx_keyframer import GAPKeyframer
from .multi_image_loader import GAPMultiImageLoader
from .ltx_sequencer import GAPSequencer
from .speech_length_calculator import GAPSpeechLengthCalculator
from .load_audio_ui import GAPLoadAudioUI
from .load_video_ui import GAPLoadVideoUI
from .clip_editor import GAPClipEditor
from .layer_compositor import GAPLayerComposer
from .video_exporter import GAPVideoExporter
from .transition_composer import GAPTransitionComposer
from .motion_text_fx import GAPMotionTextFX
from .ltx_director import GAPDirector
from .ltx_director_guide import GAPDirectorGuide
from .smart_timeline_director_bridge import GAPSmartTimelineDirectorBridge
from .smart_timeline_first_last_guide_prep import GAPSmartTimelineFirstLastGuidePrep
from .smart_timeline_guide_video_prep import GAPSmartTimelineGuideVideoPrep
from .smart_timeline_guide_video_sequencer import GAPSmartTimelineGuideVideoSequencer
from .smart_timeline_handoff_bridge import GAPSmartTimelineHandoffBridge
from .smart_timeline_planner import GAPSmartTimelinePlanner
from .smart_timeline_contract_selector import GAPSmartTimelineContractSelector
from .smart_timeline_router import GAPSmartTimelineRouter
from .smart_timeline_supervisor import GAPSmartTimelineSupervisor
from .smart_timeline_assembler import GAPSmartTimelineAssembler
from comfy_api.latest import ComfyExtension, io
from typing_extensions import override

class PromptRelay(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [
            GAPDirector,
            GAPDirectorGuide
        ]

async def comfy_entrypoint() -> PromptRelay:
    return PromptRelay()
    
NODE_CLASS_MAPPINGS = {
    "GAPKeyframer": GAPKeyframer,
    "GAPMultiImageLoader": GAPMultiImageLoader,
    "GAPSequencer": GAPSequencer,
    "GAPSpeechLengthCalculator": GAPSpeechLengthCalculator,
    "GAPLoadAudioUI": GAPLoadAudioUI,
    "GAPLoadVideoUI": GAPLoadVideoUI,
    "GAPClipEditor": GAPClipEditor,
    "GAPLayerComposer": GAPLayerComposer,
    "GAPVideoExporter": GAPVideoExporter,
    "GAPTransitionComposer": GAPTransitionComposer,
    "GAPMotionTextFX": GAPMotionTextFX,
    "GAPDirector": GAPDirector,
    "GAPDirectorGuide": GAPDirectorGuide,
    "GAPSmartTimelineDirectorBridge": GAPSmartTimelineDirectorBridge,
    "GAPSmartTimelineFirstLastGuidePrep": GAPSmartTimelineFirstLastGuidePrep,
    "GAPSmartTimelineGuideVideoPrep": GAPSmartTimelineGuideVideoPrep,
    "GAPSmartTimelineGuideVideoSequencer": GAPSmartTimelineGuideVideoSequencer,
    "GAPSmartTimelineHandoffBridge": GAPSmartTimelineHandoffBridge,
    "GAPSmartTimelinePlanner": GAPSmartTimelinePlanner,
    "GAPSmartTimelineContractSelector": GAPSmartTimelineContractSelector,
    "GAPSmartTimelineRouter": GAPSmartTimelineRouter,
    "GAPSmartTimelineSupervisor": GAPSmartTimelineSupervisor,
    "GAPSmartTimelineAssembler": GAPSmartTimelineAssembler,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "GAPKeyframer": "Geekatplay Keyframer",
    "GAPMultiImageLoader": "Geekatplay Multi Image Loader",
    "GAPSequencer": "Geekatplay Sequencer",
    "GAPSpeechLengthCalculator": "Geekatplay Speech Timing",
    "GAPLoadAudioUI": "Geekatplay Audio Loader",
    "GAPLoadVideoUI": "Geekatplay Video Loader",
    "GAPClipEditor": "Geekatplay Clip Editor",
    "GAPLayerComposer": "Geekatplay Layer Composer",
    "GAPVideoExporter": "Geekatplay Video Exporter",
    "GAPTransitionComposer": "Geekatplay Transition Composer",
    "GAPMotionTextFX": "Geekatplay Motion Text FX",
    "GAPDirector": "Geekatplay Timeline Director",
    "GAPDirectorGuide": "Geekatplay Director Guide",
    "GAPSmartTimelineDirectorBridge": "Geekatplay Smart Timeline Director Bridge",
    "GAPSmartTimelineFirstLastGuidePrep": "Geekatplay Smart Timeline First-Last Guide Prep",
    "GAPSmartTimelineGuideVideoPrep": "Geekatplay Smart Timeline Guide Video Prep",
    "GAPSmartTimelineGuideVideoSequencer": "Geekatplay Smart Timeline Guide Video Sequencer",
    "GAPSmartTimelineHandoffBridge": "Geekatplay Smart Timeline Handoff Bridge",
    "GAPSmartTimelinePlanner": "Geekatplay Smart Timeline Planner",
    "GAPSmartTimelineContractSelector": "Geekatplay Smart Timeline Contract Selector",
    "GAPSmartTimelineRouter": "Geekatplay Smart Timeline Router",
    "GAPSmartTimelineSupervisor": "Geekatplay Smart Timeline Supervisor",
    "GAPSmartTimelineAssembler": "Geekatplay Smart Timeline Assembler",
}

WEB_DIRECTORY = "./js"

__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS', 'WEB_DIRECTORY']