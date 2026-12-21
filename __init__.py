import logging
import os
import shutil

import folder_paths

from .ltx_keyframer import GAPKeyframer
from .multi_image_loader import GAPMultiImageLoader
from .ltx_sequencer import GAPSequencer
from .speech_length_calculator import GAPSpeechLengthCalculator
from .load_audio_ui import GAPLoadAudioUI
from .audio_bed_mixer import GAPAudioBedMixer
from .load_video_ui import GAPLoadVideoUI
from .clip_editor import GAPClipEditor
from .layer_compositor import GAPLayerComposer
from .video_exporter import GAPVideoExporter
from .transition_composer import GAPTransitionComposer
from .motion_text_fx import GAPMotionTextFX
from .text_exporter import GAPTextExporter
from .ltx_director import GAPDirector
from .ltx_director_guide import GAPDirectorGuide
from .smart_timeline_director_render import GAPSmartTimelineDirectorRender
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
from .int_math import GAPIntAffine
from .timeline import routes
from .timeline.nodes import GAPTimelineFrame, GAPTimelineGenerate, GAPTimelineResult, GAPTimelineSaveShot, GAPVideoTimelineEditor
from .v2_nodes import V2_NODE_CLASS_MAPPINGS, V2_NODE_DISPLAY_NAME_MAPPINGS
from . import catalog_routes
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
    "GAPAudioBedMixer": GAPAudioBedMixer,
    "GAPLoadVideoUI": GAPLoadVideoUI,
    "GAPClipEditor": GAPClipEditor,
    "GAPLayerComposer": GAPLayerComposer,
    "GAPVideoExporter": GAPVideoExporter,
    "GAPTransitionComposer": GAPTransitionComposer,
    "GAPMotionTextFX": GAPMotionTextFX,
    "GAPTextExporter": GAPTextExporter,
    "GAPDirector": GAPDirector,
    "GAPDirectorGuide": GAPDirectorGuide,
    "GAPSmartTimelineDirectorRender": GAPSmartTimelineDirectorRender,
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
    "GAPIntAffine": GAPIntAffine,
    "GAPVideoTimelineEditor": GAPVideoTimelineEditor,
    "GAPTimelineGenerate": GAPTimelineGenerate,
    "GAPTimelineResult": GAPTimelineResult,
    "GAPTimelineFrame": GAPTimelineFrame,
    "GAPTimelineSaveShot": GAPTimelineSaveShot,
    **V2_NODE_CLASS_MAPPINGS,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "GAPKeyframer": "Geekatplay Keyframer",
    "GAPMultiImageLoader": "Geekatplay Multi Image Loader",
    "GAPSequencer": "Geekatplay Sequencer",
    "GAPSpeechLengthCalculator": "Geekatplay Speech Timing",
    "GAPLoadAudioUI": "Geekatplay Audio Loader",
    "GAPAudioBedMixer": "Geekatplay Audio Bed Mixer",
    "GAPLoadVideoUI": "Geekatplay Video Loader",
    "GAPClipEditor": "Geekatplay Clip Editor",
    "GAPLayerComposer": "Geekatplay Layer Composer",
    "GAPVideoExporter": "Geekatplay Video Exporter",
    "GAPTransitionComposer": "Geekatplay Transition Composer",
    "GAPMotionTextFX": "Geekatplay Motion Text FX",
    "GAPTextExporter": "Geekatplay Text Exporter",
    "GAPDirector": "Geekatplay Timeline Director",
    "GAPDirectorGuide": "Geekatplay Director Guide",
    "GAPSmartTimelineDirectorRender": "Geekatplay Smart Timeline Director Render",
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
    "GAPIntAffine": "Geekatplay Int Affine",
    "GAPVideoTimelineEditor": "Geekatplay Video Timeline Editor",
    "GAPTimelineGenerate": "Geekatplay Timeline Generate",
    "GAPTimelineResult": "Geekatplay Timeline Result",
    "GAPTimelineFrame": "Geekatplay Timeline Frame",
    "GAPTimelineSaveShot": "Geekatplay Timeline Save Shot",
    **V2_NODE_DISPLAY_NAME_MAPPINGS,
}

WEB_DIRECTORY = "./js"


def _install_example_media():
    """The example workflows load these files from the input folder."""
    source = os.path.join(os.path.dirname(__file__), "docs", "assets", "timeline-example")
    target = os.path.join(folder_paths.get_input_directory(), "geekatplay_example")
    try:
        os.makedirs(target, exist_ok=True)
        for name in os.listdir(source):
            if not os.path.exists(os.path.join(target, name)):
                shutil.copyfile(os.path.join(source, name), os.path.join(target, name))
    except OSError as error:
        logging.warning("Geekatplay example media was not copied: %s", error)


_install_example_media()

__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS', 'WEB_DIRECTORY']