"""The speech model, in a process of its own so that closing it frees all graphics memory.

Reads one JSON job per line and answers with one JSON line. It uses no network.
To swap speech engines, keep the same jobs and answers.
"""
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                  USE_HUB_KERNELS="NO", TOKENIZERS_PARALLELISM="false")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths
from languages import LANGUAGES


def add_runtime():
    """A new Windows may lack Microsoft's C++ files, which PyTorch needs. Qt brings a copy of them."""
    if not (Path(os.environ["SystemRoot"]) / "System32" / "msvcp140.dll").is_file():
        import importlib.util
        os.add_dll_directory(str(Path(importlib.util.find_spec("PySide6").origin).parent))


class Model:
    def __init__(self):
        add_runtime()
        import torch
        from omnivoice import OmniVoice
        if not torch.cuda.is_available():
            raise RuntimeError("No NVIDIA graphics card was found")
        self.torch = torch
        self.model = OmniVoice.from_pretrained(str(paths.MODEL), device_map="cuda:0", dtype=torch.float16)
        self.rate = self.model.sampling_rate
        self.prompts = {}

    def memory(self):
        return {"used": self.torch.cuda.memory_reserved(),
                "total": self.torch.cuda.get_device_properties(0).total_memory,
                "card": self.torch.cuda.get_device_name(0)}

    def prompt(self, clip, words, language):
        from omnivoice.models.omnivoice import VoiceClonePrompt
        from voices import RATE, read_audio
        if clip:
            key = hashlib.sha256(Path(clip).read_bytes() + words.encode()).hexdigest()[:24]
        else:
            words, key = LANGUAGES[language].starter, f"starter-{language}"
        if key in self.prompts:
            return self.prompts[key]
        saved = paths.CACHE / f"{key}.pt"
        if saved.is_file():
            prompt = VoiceClonePrompt.load(str(saved))
        else:
            samples = read_audio(clip) if clip else self.model.generate(text=words, language=language)[0]
            self.torch.cuda.empty_cache()
            prompt = self.model.create_voice_clone_prompt(
                ref_audio=(self.torch.from_numpy(samples), RATE), ref_text=words)
            paths.CACHE.mkdir(parents=True, exist_ok=True)
            prompt.save(str(saved))
        self.prompts[key] = prompt
        return prompt

    def run(self, job):
        options = {"text": job["text"], "language": job["language"], "num_step": job.get("steps", 32)}
        if job.get("instruct"):
            options["instruct"] = job["instruct"]
        else:
            options["voice_clone_prompt"] = self.prompt(job.get("clip"), job.get("words", ""), job["language"])
            if job.get("speed", 1) != 1:
                options["speed"] = job["speed"]
        samples = self.model.generate(**options)[0].astype("float32").reshape(-1)
        if job.get("instruct"):
            self.torch.cuda.empty_cache()  # inventing a voice needs much more memory than using one
        return samples


def main():
    import numpy as np
    answers, sys.stdout = sys.stdout, sys.stderr  # libraries may print; keep answers clean

    def send(**data):
        print(json.dumps(data), file=answers, flush=True)

    try:
        model = Model()
    except Exception as error:
        send(fatal=f"{type(error).__name__}: {error}")
        raise
    send(ready=True, rate=model.rate, memory=model.memory())
    for line in sys.stdin:
        try:
            samples = model.run(json.loads(line))
            if not samples.size or not np.isfinite(samples).all():
                raise ValueError("The model returned no usable sound")
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
            send(audio=base64.b64encode(pcm).decode(), memory=model.memory())
        except Exception as error:
            send(error=f"{type(error).__name__}: {error}")


if __name__ == "__main__":
    main()
