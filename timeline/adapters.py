"""Native ComfyUI graphs for each model family, following the bundled reference workflows.

Every adapter receives a GraphBuilder, a shot request and the resolved model files, and
returns links to the decoded images and, when the model generates sound, its audio.
"""


DISTILLED_SIGMAS = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"


def _unet(g, name, label="unet"):
    return g.node("UNETLoader", label, unet_name=name, weight_dtype="default").out(0)


def _clip(g, name, kind):
    return g.node("CLIPLoader", "clip", clip_name=name, type=kind, device="default").out(0)


def _dual_clip(g, files, kind):
    return g.node("DualCLIPLoader", "clip", clip_name1=files["text_encoder"], clip_name2=files["text_encoder_2"], type=kind, device="default").out(0)


def _vae(g, name, label="vae"):
    return g.node("VAELoader", label, vae_name=name).out(0)


def _prompts(g, clip, request):
    return tuple(g.node("CLIPTextEncode", label, clip=clip, text=request[key]).out(0) for label, key in (("positive", "prompt"), ("negative", "negative")))


def _shift(g, model, shift, label="shift"):
    return g.node("ModelSamplingSD3", label, model=model, shift=shift).out(0)


def _size(request):
    return {"width": request["width"], "height": request["height"], "length": request["frames"], "batch_size": 1}


def _ksampler(g, model, positive, negative, latent, request, sampler, scheduler):
    settings = request["settings"]
    return g.node("KSampler", "sample", model=model, positive=positive, negative=negative, latent_image=latent, seed=request["seed"],
                  steps=settings["steps"], cfg=settings["cfg"], sampler_name=sampler, scheduler=scheduler, denoise=1.0).out(0)


def _custom_sample(g, request, guider, sigmas, latent, sampler):
    noise = g.node("RandomNoise", "noise", noise_seed=request["seed"]).out(0)
    return g.node("SamplerCustomAdvanced", "sample", noise=noise, guider=guider, sampler=sampler, sigmas=sigmas, latent_image=latent)


def _sampler(g, name):
    return g.node("KSamplerSelect", "sampler", sampler_name=name).out(0)


def _simple_sigmas(g, model, steps):
    return g.node("BasicScheduler", "sigmas", model=model, scheduler="simple", steps=steps, denoise=1.0).out(0)


def _decode(g, samples, vae):
    return g.node("VAEDecode", "decode", samples=samples, vae=vae).out(0)


def _ltx(g, request, clip, vae, audio_vae, guider):
    positive, negative = _prompts(g, clip, request)
    conditioning = g.node("LTXVConditioning", "conditioning", positive=positive, negative=negative, frame_rate=float(request["fps"]))
    positive, negative = conditioning.out(0), conditioning.out(1)
    latent = g.node("EmptyLTXVLatentVideo", "latent", **_size(request)).out(0)
    for label, image, index in (("first", request["first"], 0), ("last", request["last"], request["endpoint_index"])):
        if image is not None:
            prepared = g.node("LTXVPreprocess", f"{label}_prepared", image=image, img_compression=18).out(0)
            guide = g.node("LTXVAddGuide", f"{label}_guide", positive=positive, negative=negative, vae=vae, latent=latent, image=prepared, frame_idx=index, strength=0.7)
            positive, negative, latent = guide.out(0), guide.out(1), guide.out(2)
    audio = g.node("LTXVEmptyLatentAudio", "audio_latent", frames_number=request["frames"], frame_rate=request["fps"], batch_size=1, audio_vae=audio_vae).out(0)
    joint = g.node("LTXVConcatAVLatent", "joint", video_latent=latent, audio_latent=audio).out(0)
    sigmas = g.node("ManualSigmas", "sigmas", sigmas=DISTILLED_SIGMAS).out(0)
    sampler = g.node("SamplerEulerAncestral", "sampler", eta=0.0, s_noise=1.0).out(0)
    sampled = _custom_sample(g, request, guider(positive, negative), sigmas, joint, sampler)
    split = g.node("LTXVSeparateAVLatent", "split", av_latent=sampled.out(1))
    cropped = g.node("LTXVCropGuides", "crop", positive=positive, negative=negative, latent=split.out(0))
    images = g.node("VAEDecodeTiled", "decode", samples=cropped.out(2), vae=vae, tile_size=768, overlap=64, temporal_size=4096, temporal_overlap=64).out(0)
    return images, g.node("LTXVAudioVAEDecode", "decode_audio", samples=split.out(1), audio_vae=audio_vae).out(0)


def ltx25(g, request, files):
    model = _unet(g, files["model"])
    clip, vae, audio_vae = _clip(g, files["text_encoder"], "ltxv"), _vae(g, files["vae"]), _vae(g, files["audio_vae"], "audio_vae")
    return _ltx(g, request, clip, vae, audio_vae, lambda positive, negative: g.node("LTXVDualCFGGuider", "guider", model=model, positive=positive, negative=negative, video_cfg=1.0, audio_cfg=1.0).out(0))


def ltx23(g, request, files):
    checkpoint = g.node("CheckpointLoaderSimple", "checkpoint", ckpt_name=files["model"])
    clip = g.node("LTXAVTextEncoderLoader", "clip", text_encoder=files["text_encoder"], ckpt_name=files["model"], device="default").out(0)
    audio_vae = g.node("LTXVAudioVAELoader", "audio_vae", ckpt_name=files["model"]).out(0)
    return _ltx(g, request, clip, checkpoint.out(2), audio_vae, lambda positive, negative: g.node("CFGGuider", "guider", model=checkpoint.out(0), positive=positive, negative=negative, cfg=1.0).out(0))


def ltxv(g, request, files):
    checkpoint = g.node("CheckpointLoaderSimple", "checkpoint", ckpt_name=files["model"])
    model, vae = checkpoint.out(0), checkpoint.out(2)
    positive, negative = _prompts(g, _clip(g, files["text_encoder"], "ltxv"), request)
    if request["first"] is None:
        latent = g.node("EmptyLTXVLatentVideo", "latent", **_size(request)).out(0)
    else:
        node = g.node("LTXVImgToVideo", "latent", positive=positive, negative=negative, vae=vae, image=request["first"], strength=1.0, **_size(request))
        positive, negative, latent = node.out(0), node.out(1), node.out(2)
    conditioning = g.node("LTXVConditioning", "conditioning", positive=positive, negative=negative, frame_rate=float(request["fps"]))
    guider = g.node("CFGGuider", "guider", model=model, positive=conditioning.out(0), negative=conditioning.out(1), cfg=1.0).out(0)
    sigmas = g.node("ManualSigmas", "sigmas", sigmas=DISTILLED_SIGMAS).out(0)
    return _decode(g, _custom_sample(g, request, guider, sigmas, latent, _sampler(g, "euler_ancestral")).out(0), vae), None


def wan22_moe(g, request, files):
    settings = request["settings"]
    family = "t2v" if request["mode"] == "t2v" else "i2v"
    models = {}
    for noise in ("high", "low"):
        model = _unet(g, files[f"{family}_{noise}"], f"{family}_{noise}")
        model = g.node("LoraLoaderModelOnly", f"{family}_{noise}_lora", model=model, lora_name=files[f"{family}_{noise}_lora"], strength_model=1.0).out(0)
        models[noise] = _shift(g, model, settings["shift"], f"{family}_{noise}_shift")
    clip, vae = _clip(g, files["text_encoder"], "wan"), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    if request["mode"] == "t2v":
        latent = g.node("EmptyHunyuanLatentVideo", "latent", **_size(request)).out(0)
    else:
        images = {name: image for name, image in (("start_image", request["first"]), ("end_image", request["last"])) if image is not None}
        latent_node = "WanFirstLastFrameToVideo" if "end_image" in images else "WanImageToVideo"
        node = g.node(latent_node, "latent", positive=positive, negative=negative, vae=vae, **_size(request), **images)
        positive, negative, latent = node.out(0), node.out(1), node.out(2)
    steps = max(2, settings["steps"])
    common = {"positive": positive, "negative": negative, "steps": steps, "cfg": settings["cfg"], "sampler_name": "euler", "scheduler": "simple"}
    high = g.node("KSamplerAdvanced", "sample_high", model=models["high"], latent_image=latent, add_noise="enable", noise_seed=request["seed"], start_at_step=0, end_at_step=steps // 2, return_with_leftover_noise="enable", **common).out(0)
    low = g.node("KSamplerAdvanced", "sample_low", model=models["low"], latent_image=high, add_noise="disable", noise_seed=0, start_at_step=steps // 2, end_at_step=10000, return_with_leftover_noise="disable", **common).out(0)
    return _decode(g, low, vae), None


def wan22_5b(g, request, files):
    clip, vae = _clip(g, files["text_encoder"], "wan"), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    start = {} if request["first"] is None else {"start_image": request["first"]}
    latent = g.node("Wan22ImageToVideoLatent", "latent", vae=vae, **_size(request), **start).out(0)
    model, sampler = _unet(g, files["model"]), "uni_pc"
    if "lora" in files:
        model, sampler = g.node("LoraLoaderModelOnly", "lora", model=model, lora_name=files["lora"], strength_model=1.0).out(0), "euler"
    samples = _ksampler(g, _shift(g, model, request["settings"]["shift"]), positive, negative, latent, request, sampler, "simple")
    # A full-frame decode of this VAE needs about 10 GB at 1280x704.
    return g.node("VAEDecodeTiled", "decode", samples=samples, vae=vae, tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8).out(0), None


def wan21(g, request, files):
    clip, vae = _clip(g, files["text_encoder"], "wan"), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    if request["mode"] == "t2v":
        model = _unet(g, files["model"])
        latent = g.node("EmptyHunyuanLatentVideo", "latent", **_size(request)).out(0)
    else:
        model = _unet(g, files["i2v_model"])
        vision_model = g.node("CLIPVisionLoader", "vision_model", clip_name=files["clip_vision"]).out(0)
        vision = g.node("CLIPVisionEncode", "vision", clip_vision=vision_model, image=request["first"], crop="none").out(0)
        node = g.node("WanImageToVideo", "latent", positive=positive, negative=negative, vae=vae, clip_vision_output=vision, start_image=request["first"], **_size(request))
        positive, negative, latent = node.out(0), node.out(1), node.out(2)
    model = _shift(g, model, request["settings"]["shift"])
    return _decode(g, _ksampler(g, model, positive, negative, latent, request, "uni_pc", "simple"), vae), None


def causal_forcing(g, request, files):
    clip, vae, model = _clip(g, files["text_encoder"], "wan"), _vae(g, files["vae"]), _unet(g, files["model"])
    positive = g.node("CLIPTextEncode", "positive", clip=clip, text=request["prompt"]).out(0)
    if request["first"] is None:
        latent = g.node("EmptyARVideoLatent", "latent", **_size(request)).out(0)
    else:
        node = g.node("ARVideoI2V", "latent", model=model, vae=vae, start_image=request["first"], **_size(request))
        model, latent = node.out(0), node.out(1)
    guider = g.node("BasicGuider", "guider", model=model, conditioning=positive).out(0)
    sampler = g.node("SamplerARVideo", "sampler", num_frame_per_block=1).out(0)
    return _decode(g, _custom_sample(g, request, guider, _simple_sigmas(g, model, request["settings"]["steps"]), latent, sampler).out(0), vae), None


def minimax(g, request, files):
    clip, vae, audio_vae = _clip(g, files["text_encoder"], "minimax"), _vae(g, files["vae"]), _vae(g, files["audio_vae"], "audio_vae")
    size = {"width": request["width"], "height": request["height"], "length": request["frames"]}
    if request["mode"] == "ref2v":
        # The 4-step reference LoRA paints bright blobs into the picture, so this mode runs without it.
        model, steps = _unet(g, files["ref_model"]), request["settings"]["reference_steps"]
        images = {f"ref_images.ref_image_{index}": image for index, image in enumerate(request["references"])}
        node = g.node("MiniMaxH3ReferenceToVideo", "conditioning", clip=clip, vae=vae, audio_vae=audio_vae, prompt=request["prompt"], ref_image_size="match", **size, **images)
        positive = node.out(0)
    else:
        steps = request["settings"]["steps"]
        model = g.node("LoraLoaderModelOnly", "lora", model=_unet(g, files["model"]), lora_name=files["lora"], strength_model=1.0).out(0)
        first = {} if request["first"] is None else {"first_frame": request["first"]}
        node = g.node("MiniMaxH3ImageToVideo", "conditioning", clip=clip, vae=vae, prompt=request["prompt"], **size, **first)
        positive = node.out(0)
        if request["last"] is not None:
            # The node's own last_frame input pins the end of the padded generation, which would be trimmed away.
            positive = g.node("MiniMaxH3AddGuide", "last_guide", positive=positive, vae=vae, latent=node.out(1), image=request["last"], frame_idx=request["endpoint_index"]).out(0)
    guider = g.node("BasicGuider", "guider", model=model, conditioning=positive).out(0)
    sampled = _custom_sample(g, request, guider, _simple_sigmas(g, model, steps), node.out(1), _sampler(g, "res_multistep")).out(0)
    return _decode(g, sampled, vae), g.node("VAEDecodeAudio", "decode_audio", samples=sampled, vae=audio_vae).out(0)


def hunyuan15(g, request, files):
    clip, vae, settings = _dual_clip(g, files, "hunyuan_video_15"), _vae(g, files["vae"]), request["settings"]
    positive, negative = _prompts(g, clip, request)
    if request["mode"] == "t2v":
        model = _unet(g, files["model"])
        latent = g.node("EmptyHunyuanVideo15Latent", "latent", **_size(request)).out(0)
    else:
        model = _unet(g, files["i2v_model"])
        vision_model = g.node("CLIPVisionLoader", "vision_model", clip_name=files["clip_vision"]).out(0)
        vision = g.node("CLIPVisionEncode", "vision", clip_vision=vision_model, image=request["first"], crop="center").out(0)
        node = g.node("HunyuanVideo15ImageToVideo", "latent", positive=positive, negative=negative, vae=vae, start_image=request["first"], clip_vision_output=vision, **_size(request))
        positive, negative, latent = node.out(0), node.out(1), node.out(2)
    guider = g.node("CFGGuider", "guider", model=_shift(g, model, settings["shift"]), positive=positive, negative=negative, cfg=settings["cfg"]).out(0)
    return _decode(g, _custom_sample(g, request, guider, _simple_sigmas(g, model, settings["steps"]), latent, _sampler(g, "euler")).out(0), vae), None


def hunyuan(g, request, files):
    clip, vae, settings = _dual_clip(g, files, "hunyuan_video"), _vae(g, files["vae"]), request["settings"]
    model = _unet(g, files["model"])
    positive = g.node("CLIPTextEncode", "positive", clip=clip, text=request["prompt"]).out(0)
    guidance = g.node("FluxGuidance", "guidance", conditioning=positive, guidance=settings["guidance"]).out(0)
    guider = g.node("BasicGuider", "guider", model=_shift(g, model, settings["shift"]), conditioning=guidance).out(0)
    latent = g.node("EmptyHunyuanLatentVideo", "latent", **_size(request)).out(0)
    return _decode(g, _custom_sample(g, request, guider, _simple_sigmas(g, model, settings["steps"]), latent, _sampler(g, "euler")).out(0), vae), None


def _text_model(g, request, files, clip_type, latent_node):
    clip, vae = _clip(g, files["text_encoder"], clip_type), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    latent = g.node(latent_node, "latent", **_size(request)).out(0)
    return _decode(g, _ksampler(g, _unet(g, files["model"]), positive, negative, latent, request, "euler", "simple"), vae), None


def cogvideox(g, request, files):
    return _text_model(g, request, files, "cogvideox", "EmptyHunyuanLatentVideo")


def mochi(g, request, files):
    return _text_model(g, request, files, "mochi", "EmptyMochiLatentVideo")


def cosmos2(g, request, files):
    clip, vae = _clip(g, files["text_encoder"], "cosmos"), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    images = {name: image for name, image in (("start_image", request["first"]), ("end_image", request["last"])) if image is not None}
    latent = g.node("CosmosPredict2ImageToVideoLatent", "latent", vae=vae, **_size(request), **images).out(0)
    return _decode(g, _ksampler(g, _unet(g, files["model"]), positive, negative, latent, request, "euler", "simple"), vae), None


def kandinsky5(g, request, files):
    clip, vae = _dual_clip(g, files, "kandinsky5"), _vae(g, files["vae"])
    positive, negative = _prompts(g, clip, request)
    start = {} if request["first"] is None else {"start_image": request["first"]}
    node = g.node("Kandinsky5ImageToVideo", "latent", positive=positive, negative=negative, vae=vae, **_size(request), **start)
    model = _shift(g, _unet(g, files["model" if request["mode"] == "t2v" else "i2v_model"]), request["settings"]["shift"])
    samples = _ksampler(g, model, node.out(0), node.out(1), node.out(2), request, "euler_ancestral", "beta")
    if request["first"] is not None:
        samples = g.node("ReplaceVideoLatentFrames", "restore_start", destination=samples, source=node.out(3), index=0).out(0)
        samples = g.node("NormalizeVideoLatentStart", "normalize_start", latent=samples, start_frame_count=4, reference_frame_count=5).out(0)
    return _decode(g, samples, vae), None


def svd(g, request, files):
    settings = request["settings"]
    checkpoint = g.node("ImageOnlyCheckpointLoader", "checkpoint", ckpt_name=files["model"])
    node = g.node("SVD_img2vid_Conditioning", "latent", clip_vision=checkpoint.out(1), init_image=request["first"], vae=checkpoint.out(2), width=request["width"], height=request["height"],
                  video_frames=request["frames"], motion_bucket_id=settings["motion_bucket"], fps=request["fps"], augmentation_level=0.0)
    model = g.node("VideoLinearCFGGuidance", "guidance", model=checkpoint.out(0), min_cfg=1.0).out(0)
    return _decode(g, _ksampler(g, model, node.out(0), node.out(1), node.out(2), request, "euler", "karras"), checkpoint.out(2)), None


ADAPTERS = {adapter.__name__: adapter for adapter in (ltx25, ltx23, ltxv, wan22_moe, wan22_5b, wan21, causal_forcing, minimax, hunyuan15, hunyuan, cogvideox, mochi, cosmos2, kandinsky5, svd)}
