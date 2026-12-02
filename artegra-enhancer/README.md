<p align="center">
  <img src="docs/assets/hero.png" width="100%" alt="Artegra Enhancer (Beta). The Studio Artegra brandmark, its three blocks cut into finer and finer tiles from left to right, beside the product name.">
</p>

# Artegra Enhancer (Beta)

Artegra Enhancer upscales architectural renders on your own Windows computer, using an NVIDIA RTX graphics card. Studio Artegra made it for visualisation artists who need larger, sharper images for print and presentation, without sending their work to an online service.

**[Download the installer for Windows](https://github.com/freddiefiasco/STUDIO-ARTEGRA/releases/download/artegra-enhancer-v6.0.0-beta.1/ArtegraEnhancer-6.0.0b1-Setup.exe)** (version 6.0.0 Beta 1)

Experienced users can take the [portable ZIP](https://github.com/freddiefiasco/STUDIO-ARTEGRA/releases/download/artegra-enhancer-v6.0.0-beta.1/ArtegraEnhancer-6.0.0b1-windows-x64.zip) instead. Checksums, the SBOM and the release notes are on the [release page](https://github.com/freddiefiasco/STUDIO-ARTEGRA/releases/tag/artegra-enhancer-v6.0.0-beta.1).

![The Artegra Enhancer window. Two renders wait in the image list on the left, the selected one fills the middle, and Mode, Scale, Look, Detail, Protect and Output are on the right, with Upscale 2 images at 2× at the bottom.](docs/assets/screens/screen-queued.png)

<sub>The screens on this page come from the app's demo engine with synthetic test pictures, so the times they show are not real. They show the 5.0 window and have not been remade for 6.0 yet.</sub>

## What you need

| | Needed |
| --- | --- |
| Windows | 64-bit Windows 11 22H2 or newer, or Windows 10 22H2. Tested on Windows 11. |
| Graphics card | An NVIDIA RTX card with at least 8 GB of graphics memory. Tested on the RTX 5090. |
| Graphics driver | An NVIDIA Studio driver: 595 or newer is recommended, 580 is the oldest that works. |
| System memory | 32 GB or more; 64 GB for the larger upscales. A 32 GB PC makes small upscales, such as Redux 2× of a 1920 × 1080 image; see [which engine makes which size](#which-engine-makes-which-size). With less than 32 GB, setup stops before the large downloads. A larger pagefile does not change this. |
| Disk space | About 40 GB free on an SSD for setup, plus room for your images. The models and the image engine take about 22 GiB. |
| Internet | For the first installation and for Repair. Your images stay on your computer. |

Windows on ARM, 32-bit Windows and Windows 11 21H2 are not supported, and Windows Server is untested. There is no Mac or Linux version.

| Graphics card | Graphics memory | In this Beta |
| --- | --- | --- |
| RTX 5090 | 32 GB | Tested |
| RTX 4090, RTX 3090 | 24 GB | Expected to work, not tested yet |
| RTX 5080, RTX 4080 | 16 GB | Expected to work, not tested yet |
| RTX 3080 | 10 or 12 GB | Experimental, not tested yet |
| Laptop RTX cards | Varies | Not tested |

On cards with 24 GB or less, the app's **Auto** graphics memory choice uses less memory for you (**Use less memory**, called Save GPU memory before 6.0). The full list and its sources are in [the compatibility notes](docs/COMPATIBILITY.md).

## Redux, Bolt and Turbo

| | <img src="docs/assets/mode-redux.svg" width="24" height="24" alt="Redux mark, three stacked courses"> Redux | <img src="docs/assets/mode-bolt.svg" width="24" height="24" alt="Bolt mark, a lightning strike"> Bolt | Turbo |
| --- | --- | --- | --- |
| Use it for | Finals | Drafts and quick checks | Drafts and large batches |
| Scale | 2×, 4×, 6× and 8×. Above 2× it works in two or three passes. | 2× only | 2× only |
| Look | Light, Default, Strong, Heavy and Extreme, or your own Detail settings | Light or Default | Default only |
| Image size | Up to 80 MP in. Out: about 150 MP on the Classic engine, and up to about 213 MP on the Large-image engine on a 64 GB or 128 GB PC | Up to about 9 MP | Up to 2800 × 3500 px (about 9.8 MP) |
| A 768 px crop at 2× on an RTX 5090 | About 3 minutes | About 1.5 minutes | Its passes took about a third of Redux's time on our test PCs |
| Saved as | `name_cu2x.png` | `name_cu2x_bolt.png` | `name_cu2x_turbo.png` |

Bolt is quicker and has a slightly different look. Use it to try a Look or check a composition, then make the final in Redux. A Bolt result offers **Upscale again in Redux** for exactly that.

Turbo, new in 6.0, is the quickest. Its passes took about a third of Redux's time and about two thirds of Bolt's on our test PCs. Its results can show small texture and colour differences from Redux, slightly stronger dark halos at edges on some images and, on one test image, stronger tile seams, so check them at 100 % and use Redux for finals. Turbo uses one graphics card per image. An image Turbo cannot make, because of its size or this computer's memory, stays in Redux, and the mode's row says why. Not every planned test of Turbo passed before this Beta; Studio Artegra released it anyway, and the [known issues](KNOWN-ISSUES.md#turbo-halo-reduction-beta-and-bolt-60) list what the tests found.

**Halo Reduction (beta)**, also new in 6.0, is a switch under the mode rows. It softens the light and dark outlines the enhancement leaves along strong edges. It is off by default for every image and preset; turn it on for the images you choose. It may lighten the sides of thin dark lines at 4× and above, and it is not available for Turbo images yet. Like Turbo, it ships although its tests have not all passed: check its results at 100 %.

<p>
  <img src="docs/assets/screens/screen-queued-mode.png" width="276" alt="The Mode control with Redux chosen. Redux has three stacked courses beside its name and Bolt a lightning strike.">
  <img src="docs/assets/screens/screen-results-mode.png" width="276" alt="The Mode control with Bolt chosen.">
</p>

Each mode's mark sits beside its name on the Mode control, on every image in the list and under every result, so you can see which mode made what.

## Which engine makes which size

Redux has two engines. The Classic engine, the one in 5.0.1, makes every size it can make on your computer. The Large-image engine makes only the sizes the Classic engine cannot make there, and the plan and the result's caption name the engine. These are Redux's answers for three render sizes with the default memory settings:

| Render | PC | 2× | 4× | 6× | 8× |
| --- | --- | --- | --- | --- | --- |
| 3500 × 2188 | 48 GB | Classic | Large-image | Refused | Refused |
| 3500 × 2188 | 64 GB | Classic | Large-image | Refused | Refused |
| 3500 × 2188 | 128 GB | Classic | Classic | Refused | Refused |
| 2800 × 3500 | 48 GB | Classic | Large-image | Refused | Refused |
| 2800 × 3500 | 64 GB | Classic | Large-image | Refused | Refused |
| 2800 × 3500 | 128 GB | Classic | Large-image | Refused | Refused |
| 1280 × 1600 | 48 GB | Classic | Classic | Large-image | Large-image |
| 1280 × 1600 | 64 GB | Classic | Classic | Large-image | Large-image |
| 1280 × 1600 | 128 GB | Classic | Classic | Classic | Classic |

The Large-image engine runs once the app has measured your computer's processor (about 22 to 25 minutes on our test PC); until then the larger sizes are refused, as the [known issues](KNOWN-ISSUES.md) explain. It has been run up to about 213 MP on a 64 GB PC, and up to about 157 MP on a 64 GB PC held to a 48 GB PC's memory limit. The size limits follow one rule: a computer with more memory makes at least the largest size made on a computer with less memory. On a 128 GB PC the Classic engine already makes every size up to about 150 MP, so the Large-image engine adds results longer than 16,384 px on a side and results above 150 MP, up to about 213 MP. Workstation runs reached 131 MP; above that, the 128 GB figure comes from the 64 GB PC's runs, and the 128 GB PC uses the 64 GB PC's settings for those sizes. Of the table's upscales a 32 GB PC makes only 2× of the 1280 × 1600 image; it also makes Redux 2× of a 1920 × 1080 image and 4× of a 960 × 540 image. On a 48 GB PC the two 4× Large-image renders need nearly all of its memory limit: Windows must report at least 46.7 GB for 4× of 3500 × 2188 and 47.5 GB for 4× of 2800 × 3500. On our test PC, 4× of a 3500 × 2188 render took about 84 minutes on the Large-image engine. Halos and invented changes to planting grow with each pass, so check 6× and 8× results at 100 %. The [known issues](KNOWN-ISSUES.md) list the limits.

With two identical RTX 5090 desktop cards, a single Bolt image is shared by both cards and finishes sooner. Everywhere else each Bolt image uses one card, and the finish time says so. Redux can share one image across two cards, as in the alphas; that was proven on two RTX 5090 cards only.

## A closer look

![An image being upscaled in Redux. The list shows it as working on GPU 1 with the second image next; under the picture a progress bar reads Detail pass, step 11 of 30, and the panel says 0 of 2 done with the finish time.](docs/assets/screens/screen-running.png)

While a batch runs, the list shows which card has each image, the picture shows the step it is on, and the panel gives the finish time. **Stop after current** finishes the image in progress and moves the waiting ones to Stopped, where you can queue them again.

![Finished results. The Bolt result is selected and shows its file name, terrace-study_cu2x_bolt.png, with Show file, Use these settings and Upscale again in Redux. Earlier results made in Redux are listed below it with the Redux mark.](docs/assets/screens/screen-results.png)

Each result can be compared with its original (**Before**, **After** and **Split**), opened in Explorer with **Show file**, or used as the starting point for the next run with **Use these settings**.

![Settings. Save enhanced images to Pictures, Artegra Enhancer; Graphics memory set to Auto; Updates with Check for updates and the message Artegra Enhancer (Beta) 5.0.0 Beta 1 is up to date; and Help and maintenance with Repair installation, Save support details, Open logs and Uninstall Artegra Enhancer.](docs/assets/screens/screen-settings.png)

**Preferences** holds the output folder, the graphics memory choice and, on its **Maintenance** page, **Check for updates**, **Repair installation**, **Save support details** and **Uninstall…**.

## Quick start

1. Download **ArtegraEnhancer-6.0.0b1-Setup.exe** and open it. This Beta is not code-signed, so Windows may say it protected your PC. Choose **More info**, then **Run anyway**.
2. Read the software and model terms, accept them and choose **Install**. Keep the suggested location, or choose another drive for the enhancement files.
3. Leave setup open while it downloads and checks the image engine and the models. Choose **Finish** to open Artegra Enhancer.
4. Drag your renders into the window, or choose **Add**. Choose Redux, Bolt or Turbo, a scale and a Look.
5. Choose **Upscale**. The results are saved in **Pictures → Artegra Enhancer**.

If setup is interrupted, or you use the portable ZIP, the app shows its own setup page, where you can pause and resume the downloads:

![The app's setup page while it works: Getting things ready, step 2 Prepare, the line Downloading enhancement files 1 of 6, 2.5 of 6.6 GB, a progress bar at 50 % and a Pause setup button.](docs/assets/screens/screen-setup-progress.png)

The [installation guide](INSTALL.md) covers each setup step, upgrading from an alpha, repair and uninstalling.

## Tips

- **Draft in Bolt, finish in Redux.** Bolt shows in about half the time whether a Look suits a render. When it does, choose **Upscale again in Redux** for the final. For a large batch of 2× drafts at the Default Look, Turbo is quicker still.
- **Start with Default.** Light adds fine detail and keeps each plant's species. Strong, Heavy and Extreme add more new detail and may redraw planting, so check trees and fine shapes at 100 %.
- **Go up in steps.** 4× and above take longer and add more invented detail. Try 2× first and look at it at 100 % (press 1) before you queue a larger scale.
- **Protect what must not change.** By default, Protect keeps people, furniture, vehicles, windows and glass as they are. You can add architecture.
- **Leave graphics memory on Auto.** On cards with 24 GB or less it saves memory. If an image runs out of memory, the app offers **Try again using less memory**.
- **Choose the drive at install time.** The models and the image engine take about 22 GiB. Put them on a local SSD with room to spare; a network drive works but is slower.

More in [Tips](docs/TIPS.md), including the keyboard shortcuts.

## Guides

- [Installation guide](INSTALL.md): download, setup, upgrade, repair, uninstall and checksums
- [Tips](docs/TIPS.md): choosing a mode, Looks and scales, memory, two cards and where files go
- [Questions and answers](docs/FAQ.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md): every message the app can show, with what to do
- [Known issues](KNOWN-ISSUES.md)
- [Compatibility](docs/COMPATIBILITY.md): Windows, drivers, graphics cards and memory
- [Privacy](PRIVACY.md)
- [Model sources and licences](MODEL-LICENSES.md)
- [Security](SECURITY.md)
- [Validation record](docs/VALIDATION.md): what was tested for this Beta, and how
- [Changelog](CHANGELOG.md)
- [Building from source](docs/BUILDING.md)

## Privacy

Your images are processed on your computer and are never uploaded. The app has no analytics. It goes online only when you install or repair it, to download the image engine and the models from their publishers, and when you choose **Check for updates**, which asks GitHub for the list of releases. Each enhanced image is saved with a .json file of its settings, which includes the full paths of the original and the result; remove those files before you send a folder to anyone. The details are in [PRIVACY.md](PRIVACY.md).

## Licences and model terms

The app's own code (the host, the service and the interface) is source-available under [LICENSE.txt](LICENSE.txt). The two node packs and the runtime patches are GPL-3.0. Other components keep their own licences; see [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).

The models are not part of the download. Setup fetches each one from its publisher after you accept its terms. Those terms differ from model to model, and some limit how outputs may be used, so read [MODEL-LICENSES.md](MODEL-LICENSES.md) before using results commercially. This Beta is provided for evaluation under the [beta terms](BETA-TERMS.md).

## Support and feedback

To report a problem, open **Preferences → Maintenance → Save support details**, check the file it saves, then [open an issue](https://github.com/freddiefiasco/STUDIO-ARTEGRA/issues/new/choose) and attach it. The support file leaves out your images and replaces paths, file names and addresses with `<redacted>`. [FEEDBACK.md](FEEDBACK.md) lists what a useful report includes. For a security problem, follow [SECURITY.md](SECURITY.md) and do not post its details in a public issue.

## What's new in 6.0.0 Beta 1

- **Turbo**, a third mode for drafts and large batches: 2× at the Default Look, for images up to 2800 × 3500 px (about 9.8 MP). On our test PCs its passes took about a third of Redux's time and about two thirds of Bolt's. Check its results at 100 % and use Redux for finals.
- **Halo Reduction (beta)**, an optional switch under the mode rows that softens the light and dark outlines along strong edges. It is off by default for every image and preset, and not available for Turbo images yet.
- Bolt stays at 2×.
- Setup downloads one more model file, for Turbo (about 790 MB), and asks you to accept its terms, also when you update.
- A redesigned window: the image table, the picture, a panel with the mode rows and the image settings, a status row, new dialogs and setup pages, and Preferences in place of Settings.

Turbo and Halo Reduction (beta) are released by Studio Artegra's decision although not every planned test of them passed. The [known issues](KNOWN-ISSUES.md) say what the tests found, including the limits on 32 GB and 48 GB PCs and on 12 GB cards. To update, install 6.0.0 over 5.0.2 Beta 2, 5.0.2 Beta 1 or 5.0.1 Beta 1, as [the installation guide](INSTALL.md#update-from-502-beta-2-502-beta-1-or-501-beta-1) describes. The screens on this page show the 5.0 window; they have not been remade for 6.0 yet, so they show neither Turbo nor Halo Reduction (beta).

## What's new in 5.0.2 Beta 2

- Zooming in on a result or a source now shows full-resolution detail. From 5.0.0 on, the viewer stretched the 2048 px preview beyond that size, because its requests for the detail were refused.
- Everything else is as in 5.0.2 Beta 1, below. To update, install 5.0.2 Beta 2 over 5.0.2 Beta 1 or 5.0.1 Beta 1.

## What's new in 5.0.2 Beta 1

- A second engine, the Large-image engine, makes the Redux sizes the Classic engine cannot make on your computer. On a 64 GB PC with one RTX 5090 that is 4× of 3500 × 2188 and 2800 × 3500 renders, and 6× and 8× of smaller images, up to results of about 213 MP.
- A computer with more memory makes at least the largest size made on a computer with less memory: a 128 GB PC makes the 64 GB PC's sizes, up to about 213 MP.
- Setup accepts PCs with 32 GB or 48 GB of memory. A 32 GB PC makes small upscales, such as Redux 2× of a 1920 × 1080 image.
- Every upscale 5.0.1 makes is made on the Classic engine, as in 5.0.1. Where both engines ran the same upscale on our test PCs, at 2× and 4×, their results were pixel-identical.
- With Protect on, a pass larger than about 33 MP uses far less graphics memory: 12.8 GB where 5.0.1 used 26.4 GB at 37 MP on an RTX 5090, with the same masks.
- Finish times count the work on large inputs and outputs: a Redux 6× that 5.0.1 said would take 81 min took 115 min, and 5.0.2 says 119 min for it.
- Graphics cards with 24 GB or less accept every upscale 5.0.1 accepts on them, with a note when an image may run slowly.

The first Large-image upscale on a computer needs the app to measure its processor first, and no 32 GB or 48 GB PC has run 5.0.2 yet; the [release notes](docs/RELEASE-NOTES.md) and the [known issues](KNOWN-ISSUES.md) give the details. To update, install 5.0.2 over 5.0.1 Beta 1, as [the installation guide](INSTALL.md#update-from-501-beta-1) describes.

## What's new in 5.0.1 Beta 1

- On a 64 GB PC with one RTX 5090, Redux and Bolt make 2× of 3500 × 2188 renders and Redux makes 4× of a 1280 × 1600 image, all at full quality. Redux also makes 2× of a 2800 × 3500 render, at the lighter setting its size needs. 5.0.0 Beta 1 refused them for memory.
- The memory estimate now comes from peaks measured on RTX 5090 PCs, and the app may use more of the computer's memory: 59 GB on a 64 GB PC, up from 55 GB.
- When an image does not fit in memory at the full setting, the app tries a lighter setting at the same size before refusing it, and the image's caption says so.
- Every image 5.0.0 Beta 1 could make is made exactly as before.

The largest upscales still need a 128 GB PC; the [known issues](KNOWN-ISSUES.md) list them. To update, install 5.0.1 over 5.0.0 Beta 1, as [the installation guide](INSTALL.md#update-from-500-beta-1) describes.

## What's new in 5.0.0 Beta 1

- Standard is now **Redux** and Fast is now **Bolt**, each with its own mark.
- A single Bolt image can share two identical RTX 5090 cards.
- The image workspace has all the fixes made since alpha 4.
- **Check for updates** in Settings and About.
- A Windows uninstaller in Settings, the Start menu and Installed apps.

Saved images are made by the same engine and recipes as in the alphas; only the live preview's fallback changed. On an RTX 5090 the Beta's Redux and Bolt renders matched the reference renders pixel for pixel. The full list is in the [changelog](CHANGELOG.md) and the evidence in the [validation record](docs/VALIDATION.md).

Not in this Beta: **Faster** ("Speed up upscaling") stays off, and graphics cards other than the RTX 5090 are untested.

## From source

```powershell
uv sync --locked
uv run python -m host.app --demo
```

Demo mode uses a simulated engine and no graphics card. Leave out `--demo` for real processing after setup. Release maintainers should follow [the Windows build and verification instructions](docs/BUILDING.md). The images in this README are made by [`docs/assets/make_assets.py`](docs/assets/make_assets.py).

The API calls Redux `standard` and Bolt `fast`; stored jobs and settings keep those names.
