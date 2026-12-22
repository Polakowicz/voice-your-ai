# Third-party software and models

VoiceYourAI's own code is under the [MIT license](LICENSE). The parts below are not included in this repository or its ZIP. The installer downloads them from their publishers, and **their own licenses apply**.

## Voice model

| Part | License | Main limits |
|---|---|---|
| [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) model | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) | **Non-commercial use only.** Its authors also prohibit unauthorized voice cloning, impersonation, fraud and scams. |
| [Higgs Audio v2 Tokenizer](https://huggingface.co/bosonai/higgs-audio-v2-tokenizer), included in OmniVoice | Boson Higgs Audio 2 Community License, which builds on the [Meta Llama 3 Community License](https://llama.meta.com/llama3/license/) | Follow Meta's [acceptable use policy](https://llama.meta.com/llama3/use-policy). Do not use its output to improve other large language models. Services with more than 100,000 yearly users need a separate license. |

After installation, the full Boson license is in `models\OmniVoice\audio_tokenizer\LICENSE`.

Notices required by that license:

> Built with Higgs Materials licensed from Boson AI USA, Inc., Copyright Boson AI USA, Inc., All Rights Reserved and Meta Llama 3 licensed under the Meta Llama 3 Community License, Copyright Meta Platforms, Inc., All Right Reserved

> Meta Llama 3 is licensed under the Meta Llama 3 Community License, Copyright © Meta Platforms, Inc. All Rights Reserved.

> Boson Higgs Audio 2 is licensed under the Boson Community License, Copyright © Boson AI USA, Inc. All Rights Reserved.

## Main packages

| Package | Used for | License |
|---|---|---|
| [Qt for Python](https://doc.qt.io/qtforpython-6/) (PySide6 Essentials, Shiboken6) | Window and tray icon | LGPL-3.0 (also offered under GPL) |
| [PyTorch and torchaudio](https://pytorch.org) | Running the model | BSD-3-Clause |
| NVIDIA CUDA libraries, included in PyTorch | Using the graphics card | [NVIDIA CUDA EULA](https://docs.nvidia.com/cuda/eula/index.html) |
| [omnivoice](https://github.com/k2-fsa/OmniVoice) code | Speech | Apache-2.0 |
| [Transformers](https://github.com/huggingface/transformers) | Loading the model | Apache-2.0 |
| [PyAV](https://github.com/PyAV-Org/PyAV) | Opening recordings | BSD-3-Clause |
| [FFmpeg](https://ffmpeg.org), included in PyAV | Opening recordings | LGPL-3.0 or later |
| [lingua](https://github.com/pemistahl/lingua-py) | Detecting the language | Apache-2.0 |
| [python-sounddevice](https://github.com/spatialaudio/python-sounddevice), with PortAudio | Recording and playing | MIT |
| [python-soxr](https://github.com/dofuuz/python-soxr) | Audio conversion | LGPL-2.1 or later |
| [uiautomation](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows) | Reading desktop chat windows | Apache-2.0 |
| [comtypes](https://github.com/enthought/comtypes) | Windows features | MIT |
| [NumPy](https://numpy.org) | Audio data | BSD-3-Clause and others |

The installer also downloads [Python](https://docs.python.org/3/license.html) (PSF license) and [uv](https://github.com/astral-sh/uv) (MIT or Apache-2.0).

The LGPL libraries are installed as separate, unmodified files in `.venv`, so you can replace them with your own versions.

[uv.lock](uv.lock) lists every package with its exact version. Their licenses are in the `.dist-info` folders in `.venv\Lib\site-packages` after installation.
