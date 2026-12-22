# VoiceYourAI

**Hear Claude, Codex and ChatGPT speak their replies in any voice you like.** Your own voice, a voice you have permission to use, or one the app makes up for you. Everything runs on your PC, not in the cloud.

This app was written by Claude, Anthropic's AI, with a human giving directions and testing it.

![The Home page shows the reply being read and the replies waiting](docs/home.png)

**What you can do with it**

- Ask Claude or Codex to do something, walk away from the screen and hear when it's done.
- Listen to long answers instead of reading them.
- Copy any text and have it read aloud.

**Main features**

- **Your voices:** record one, use an audio file, or let the app generate one. Add as many as you like and switch at any time.
- **17 languages:** the app detects the language of each reply by itself.
- **You choose what is read:** only final answers, or also progress, questions, code and tables.
- **Several chats at once:** replies wait in a queue, or the newest one plays first.
- **Quick controls:** pause, skip, stop, mute or replay the last reply, also with keyboard shortcuts.

**Works with** Claude Code, Claude desktop chat, Codex (beta) and ChatGPT desktop chat (beta).

> Free for **non-commercial use only**, because of the voice model's license. This is an unofficial app, not affiliated with Anthropic or OpenAI.

> [!WARNING]
> **Using someone else's voice without their permission can be illegal.** Only use your own voice or one you have clear permission to use. Never use a voice to impersonate or deceive anyone. You alone are responsible for the voices you add and how you use them.

## Install and remove

**You need:**

- Windows 11, or Windows 10 version 1809 or newer (64-bit, Intel or AMD processor)
- NVIDIA graphics card with at least 6 GB of memory, GTX 10 series or newer
  - Reading replies uses about 2 to 4 GB of graphics memory (VRAM)
  - Generating a new voice uses up to about 5 GB for a moment
  - The memory is freed after 10 minutes without speech; you can change this in **Settings**
- 16 GB of free disk space and an internet connection (it downloads about 7 GB)

**Install:**

1. Download the ZIP from the [latest release](../../releases/latest) and **extract all of it**.
2. Double-click `install.cmd`. If Windows shows a warning, choose **More info**, then **Run anyway**.
3. Answer the questions and wait until it says that VoiceYourAI is installed.

**Start using it:**

1. In the app, open **Apps and chats**. Connect Claude Code if you use it, and turn off any app you don't want to hear.
2. Open **Voices** and choose **Add voice**. Use 3 to 10 seconds of clear speech without music, and type exactly the words that are spoken. Until you add a voice, you hear a temporary one.
3. Ask Claude something and listen.

Closing the window keeps the app running beside the clock. To close it completely, right-click its icon and choose **Quit**.

**Update or repair:**

Run `install.cmd` from the newest ZIP. Your voices and settings are kept.

**Remove:**

Open Windows **Settings > Apps > Installed apps**, find VoiceYourAI and choose **Uninstall**. It asks before deleting your voices.

## Something isn't working?

**1. Ask Claude.** Seriously, this is what he's for. He wrote the whole thing, so he knows better than I do what's wrong. Codex is welcome to try too.

Open Claude Code or Codex on the PC with the problem and paste this:

```text
VoiceYourAI is installed in the VoiceYourAI folder in my user folder.
Problem: [describe what happens]
Read its README.md and the logs in data\logs, find the cause and explain it simply.
Ask me before you change anything.
```

**2. Try the quick fixes.**

| Problem | Try this |
|---|---|
| Nothing is read | Check that the app isn't muted, and that your app is turned on under **Apps and chats**. |
| Speech stops working | Choose **Settings > Restart engine**. |
| The voice sounds wrong or adds words | Check that the typed words match the recording exactly. |
| The wrong language is used | Under **Voices > Languages**, keep only the languages you use. |
| A shortcut does nothing | Another program may use it. Choose a different one under **Shortcuts**. |
| Installation fails | Run `install.cmd` again. It's safe to repeat. |

**3. Still stuck?** [Open an issue](../../issues) and describe what happened. Remove anything private first, such as your user name.

## More details

You don't need this part to use the app.

<details>
<summary><b>All settings</b></summary>

| Page | Setting | Options (default in bold) |
|---|---|---|
| Voices | Use a different voice for ChatGPT | On, **off** |
| Reading | Final answers | **On**, off |
| Reading | Progress updates (Claude Code and Codex) | On, **off** |
| Reading | Questions (Claude Code) | **On**, off |
| Reading | Code blocks, tables | **Skip**, announce, read aloud |
| Reading | Links and file paths | **Skip**, read aloud |
| Reading | Long replies | **Read everything**, first paragraph, about the first minute |
| Reading | Say which app is speaking | On, **off** |
| Apps and chats | When another reply arrives | **Add to queue**, play newest now, keep only newest, open chat only |
| Apps and chats | Read text when I copy it (only from Claude and ChatGPT apps) | On, **off** |
| Settings | Volume | 0 to 100%, **80%** |
| Settings | Speed | 0.70× to 1.50×, **1.00×** |
| Settings | Quality | **Best**, faster (about half the time) |
| Settings | Free graphics memory | After 2, **10** or 30 minutes, never |
| Settings | Start when I sign in | Chosen during installation |

![The Voices page lists the voices for each language](docs/voices.png)

</details>

<details>
<summary><b>Shortcuts</b></summary>

| Shortcut | Action |
|---|---|
| Ctrl+Shift+F7 | Replay last reply |
| Ctrl+Shift+F8 | Pause or resume |
| Ctrl+Shift+F9 | Stop all |
| Ctrl+Shift+F10 | Mute or unmute |
| Ctrl+Shift+F11 | Read copied text |
| Not set | Next voice |

You can change them on the **Shortcuts** page.

</details>

<details>
<summary><b>Languages</b></summary>

English, Polish, German, French, Spanish, Italian, Portuguese, Dutch, Czech, Ukrainian, Russian, Turkish, Swedish, Japanese, Korean, Chinese and Hindi.

Only English and Polish have been checked by ear.

</details>

<details>
<summary><b>How it reads each app</b></summary>

| App | Final answers | Progress updates | How it works |
|---|---|---|---|
| Claude Code | Yes | Yes | Hooks in Claude Code's `settings.json` that run `app\sources\hook.py` |
| Claude desktop chat | Yes | No | Reads the open chat window |
| Codex (beta) | Yes | Yes | Follows the session files in `.codex\sessions` |
| ChatGPT desktop chat (beta) | Yes | No | Reads the open chat window |

- Beta means it has only been tested with sample data so far.
- An update to the Claude or ChatGPT desktop app can break reading its window. Until it's fixed, copy the reply and press **Ctrl+Shift+F11**.
- Connecting Claude Code first saves a backup, `settings.before-voiceyourai.json`, beside its settings file. Turning the switch off removes the hooks.

</details>

<details>
<summary><b>Files and advanced settings</b></summary>

The app is installed to `VoiceYourAI` in your user folder and uses about 11 GB.

| Path | Contents |
|---|---|
| `data\settings.json` | All settings |
| `data\voices` | Your voices |
| `data\logs` | Logs |
| `models` | The voice model |

You can change every setting in the app except `port`, the local port it uses (8766 by default). To change it, quit the app first, then edit `data\settings.json`. If the port is taken, the app uses the next free one.

To install to another folder, run this in the extracted folder:

```powershell
.\install.cmd -Folder "D:\VoiceYourAI"
```

</details>

<details>
<summary><b>Privacy</b></summary>

- Replies and recordings are processed on your PC. There is no account, and no usage data is sent. After installation, the app doesn't use the internet.
- Logs contain times, text lengths and errors, not the text of your replies.
- To read Claude desktop chat and ChatGPT, the app looks at the text in their windows. You can turn off each one under **Apps and chats**.

</details>

### Licenses

The app's code is under the [MIT license](LICENSE). The voice model is downloaded separately and has its own licenses:

- **OmniVoice:** [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), for non-commercial use only
- **Higgs Audio v2 Tokenizer**, included in OmniVoice: Boson Higgs Audio 2 Community License

Built with Higgs Materials licensed from Boson AI USA, Inc., Copyright Boson AI USA, Inc., All Rights Reserved and Meta Llama 3 licensed under the Meta Llama 3 Community License, Copyright Meta Platforms, Inc., All Right Reserved.

See [THIRD_PARTY.md](THIRD_PARTY.md) for the full list.
