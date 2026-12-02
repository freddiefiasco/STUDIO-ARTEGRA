# Changelog

## 6.0.0-beta.1

- **Turbo**, a third mode beside Redux and Bolt, for drafts and large batches. It makes 2× at the Default Look only, on one graphics card per image, for images up to 2800 × 3500 px (about 9.8 MP). On our test PCs its passes took about a third of Redux's time and about two thirds of Bolt's. Its results can show small texture and colour differences from Redux, slightly stronger dark halos at edges on some images, and stronger tile seams on one test image (see [KNOWN-ISSUES.md](KNOWN-ISSUES.md)); check them at 100 % and use Redux for finals. A Turbo result is saved as `name_cu2x_turbo.png`, in the Drafts subfolder as Bolt's results are while that preference is on. An image Turbo cannot make, because of its size or this computer's memory, stays in Redux, and the mode's row says why.
- Setup downloads one more model file for Turbo, about 790 MB, and shows its terms. Over an existing installation, Setup is designed to ask you to accept the terms again before it downloads the file.
- **Halo Reduction (beta)**, an optional switch under the Mode rows. It is off by default, for every image, preset and new installation; turn it on for the images you choose. It softens the light and dark outlines the enhancement leaves along strong edges. It may lighten the sides of thin dark lines at 4× and above. It is not available for Turbo images yet: they run without it, and the switch says so. A preset keeps it with the mode.
- Bolt stays at 2×. Bolt at 4× is planned for a later version.
- A redesigned window: the image table, the picture, a panel with the mode rows and the image settings, a status row, new dialogs and setup pages, and Preferences in place of Settings.
- Turbo and Halo Reduction (beta) are released by Studio Artegra's decision although not every planned test of them passed; [VALIDATION.md](docs/VALIDATION.md) says what the tests found.

## 5.0.2-beta.2

- Zooming in on a result or a source now shows full-resolution detail. From 5.0.0 on, the viewer stretched the 2048 px preview beyond that size, because its requests for the detail were refused.
- Everything else is as in 5.0.2 Beta 1.

## 5.0.2-beta.1

On a 64 GB PC, Redux now makes 4× of 3500 × 2188 and 2800 × 3500 renders, and 6× and 8× of smaller images, up to results of about 213 MP, on a second engine. 5.0.1 refused them. Every upscale 5.0.1 makes is made on the Classic engine, as in 5.0.1.

- A second engine, the Large-image engine, makes only the sizes the Classic engine cannot make on your computer. It runs Redux only. Where both engines ran the same upscale on our test PCs, at 2× and 4×, their results were pixel-identical. The plan and the result's caption name the engine.
- The Large-image engine has been run up to about 213 MP on a 64 GB PC and refuses larger results. The size limits follow one rule: a computer with more memory makes at least the largest size made on a computer with less memory. On a 128 GB PC the Classic engine already makes every size up to about 150 MP, so the Large-image engine adds results longer than 16,384 px on a side and results above 150 MP, up to about 213 MP. Workstation runs reached 131 MP; above that, the 128 GB figure comes from the 64 GB PC's runs, and the 128 GB PC uses the 64 GB PC's settings for those sizes. 6× and 8× of 3500 × 2188 and 2800 × 3500 renders are still refused on every computer.
- Setup now accepts PCs with 32 GB of memory or more (31 GB as Windows reports it). A 32 GB PC makes small upscales on the Classic engine, such as Redux 2× of a 1920 × 1080 image and 4× of a 960 × 540 image; larger upscales need more memory, and the Large-image engine needs a 48 GB PC. A 48 GB PC also makes Redux 4× of 3500 × 2188 and 2800 × 3500 renders on the Large-image engine. No 32 GB or 48 GB PC has run 5.0.2. A 32 GB PC's sizes are the app's memory estimate at its default memory limit (29.2 GB). A 48 GB PC's Large-image limit, about 157 MP, comes from runs on a 64 GB PC held to a 48 GB PC's memory limit (45.2 GB).
- Unless your kind of processor was measured before this release, the app measures how the processor runs the Large-image engine's finish before the first Large-image upscale on a computer: about 22 to 25 minutes on our test PC's processor, longer on a slower one or for a larger image. Until then the larger sizes are refused with a note that the app will measure the processor when it is free; queue the image again once it has.
- A Large-image upscale can restart the image engine between passes and before the last step of a large pass, to give back the memory the last step held; the estimated time counts each restart.
- With Protect on, a pass whose input is larger than about 33 MP now finds the protected areas with a step that enlarges only the masks it keeps. At a 37 MP pass on an RTX 5090 it used 12.8 GB of graphics memory where 5.0.1's step used 26.4 GB, with the same masks. On a card of 24 GB or less a pass can still use shared memory, as the entry on those cards says.
- Finish times now count the work on large inputs and outputs. A Redux 6× of a 2350 × 1762 image with Protect on said 81 min and took 115 min; it now says 119 min.
- Graphics cards with 24 GB or less accept every upscale 5.0.1 accepts on them. With Protect on, the protected areas are found by the step that enlarges only the masks it keeps whenever the usual step would not fit the card; the masks are the same. An image that still needs more graphics memory than the card has is accepted as in 5.0.1, and the line under the picture begins with "May run slowly" while it waits and while it is queued. On a PC with a small and a large graphics card, both cards take images, as in 5.0.1. These upscales have not yet been run on a card of 24 GB or less.
- The processor-check messages say "about 1 minute" instead of "about 1 minutes".

## 5.0.1-beta.1

On a 64 GB PC, Redux and Bolt now make 2× of 3500 × 2188 renders, and Redux 4× of 1280 × 1600 images, at full quality. Redux also makes 2× of 2800 × 3500 renders, at the lighter setting their size needs. 5.0.0-beta.1 refused them for memory.

- The memory estimate is now fitted to peaks measured on RTX 5090 PCs, plus a 3 % margin. The old one put 2× of a 3500 × 2188 render at 61.5 GB, so a 64 GB PC refused it in both modes; it peaks at 51 GB in Bolt and 46 GB in Redux.
- The app now keeps back 4 % of the computer's memory, and at least 2.5 GB, so it may use 59 GB on a 64 GB PC and 122 GB on a 128 GB PC. 5.0.0-beta.1 kept back 10 %, and at least 4 GB.
- When an image does not fit in memory at the full setting, the app tries a lighter setting at the same size before refusing it, and the image's caption says "Uses a lighter setting to fit this computer's memory."
- Redux 4× of a 3500 × 2188 render and Redux 6× or 8× of a 1280 × 1600 image need about 65 to 90 GB: a 64 GB PC refuses them with the amount they need, and a 128 GB PC runs them.
- Bolt now says when memory is the reason it cannot take an image, instead of naming its size limit.
- An image waiting for memory now says whether another image holds the memory or it needs more than the app may use. When Windows manages the pagefile, an image no longer waits for memory forever: the room the pagefile has to grow now counts.
- A memory limit 5.0.0-beta.1 set by default becomes the new default when you update; a limit you set yourself is kept.
- A stopped image queued again after updating from 5.0.0-beta.1 keeps its finished passes.
- The tests use a fixed memory figure instead of reading the computer's, so GitHub's 16 GB test machines plan images as any other computer does, and CI runs the privacy and secret scans before the tests.
- On a computer with two cards, an engine idle on one card is stopped when an image on the other card needs its memory; it starts again when it is next needed.
- Every image 5.0.0-beta.1 could make is planned with the same passes and made exactly as before.

## 5.0.0-beta.1

Artegra Enhancer is now a beta: **Artegra Enhancer (Beta)**.

- Renamed the modes: Standard is now **Redux** and Fast is now **Bolt**, in every place you read them. Stored jobs and settings keep working.
- Added a small mark for each mode: Redux's stacked courses and Bolt's strike. They sit beside the names on the Mode control and on every queued image and result, so you can see which mode made what. Each moves once when you choose it; with reduced motion it only fades in.
- A Bolt result is saved as `name_cu2x_bolt.png`. Results named `_fast` from the alphas are still recognised.
- Brought the enhancement tab, its service and the finish-time logic up to date with all their latest fixes: Bolt is offered only after its files are checked, a single Bolt image can share two identical RTX 5090 cards, a shared image's finish time is shown correctly, and the live preview, activity and result views have their fixes. Saved images are made by the same engine and recipes as in the alphas; only the live preview's fallback changed.
- Bolt shares one image across two cards only on two identical desktop RTX 5090 cards with the original memory settings, the hardware that was proven. Everywhere else each Bolt image uses one card, and the finish time says so.
- Added **Check for updates** in Settings and a new **About** page. The check runs only when you click it and never downloads or installs anything.
- Added a Windows uninstaller: an Installed apps entry with the app's name, publisher, version and icon; a Start menu uninstall shortcut; and **Settings → Uninstall Artegra Enhancer…**. It closes only the app's own processes first, and offers to also remove the downloaded enhancement files and the settings and logs, both off by default. It never removes your images.
- Installing the Beta over an alpha upgrades it in place and keeps your models, settings, outputs and memory choice. An alpha's shortcuts are replaced.
- Added an app icon made from the Studio Artegra brandmark.
- Renamed the pilot notice to [BETA-TERMS.md](BETA-TERMS.md).
- Settings, About and the setup page now take the keyboard from the image workspace behind them, also after a click on Mode, Scale, Look or the image list: keys pressed there no longer start, remove or change images. Esc closes Settings and About. If the image engine stops while a question is open, the question closes.
- PRIVACY.md now describes the .json file saved beside each enhanced image, which holds full file paths.
- Opening the app shows "Opening your workspace" while the image engine starts, instead of the setup screen and a progress bar that never moved.
- If the image engine stops, the window says so and offers **Try again**; unfinished images carry on when it starts again.
- When an image runs out of graphics memory, **Try again with Save GPU memory** is offered (it asks first) instead of the same request.
- Slider rulers and progress tracks have more contrast.
- The enhancement tab's remembered choices (scale, Look, protected areas) are kept with the app's settings folder instead of being shared by every copy; an upgrade keeps them.
- The tab follows Windows' Animation effects setting. The close question goes away when the batch ends. The Shortcuts list no longer shows a key the window does not have. Check for updates stops on time when GitHub answers slowly.
- Two more tab fixes. With the form in Bolt, choosing a Look past Default, 4× or more, or fine-tuning now sets the Mode to Redux and says why, where before the Mode still showed Bolt while Start sent Redux. Undo of "Every waiting image set to 2×" now puts back only each image's own factor, and a Bolt image going back above 2× is put in Redux with a notice. During a long check of Bolt's files, a waiting Bolt image no longer falls back to its earlier settings.
- When the models folder has no detailed-preview decoder, the live preview shows the rough preview. It no longer looks for the decoder in a fixed location.
- The SBOM now lists what the package ships: the app, its Python packages, the bundled Python runtime and the bundled font. It no longer lists the build tools.
- The public-content scan refuses network paths. CI now scans every commit for secrets as well as the current files.
- The public-content scan reads its private words from an untracked local file, so the repository no longer holds them in any form. Without that file, as in CI, it runs only the generic checks. The installer's publisher line is exempt only in its exact form.
- New guides: [Tips](docs/TIPS.md), [Questions and answers](docs/FAQ.md) and [Troubleshooting](docs/TROUBLESHOOTING.md), which lists the messages the app can show with what to do. The README, the installation guide, the known issues and the privacy and security pages are rewritten, with screens of the app. `docs/assets/make_assets.py` makes the images offscreen, with the demo engine and synthetic pictures.
- Opening an issue on GitHub now offers forms for a problem and for an installation problem, and links to the guides.

## 0.1.0-alpha.4

- Rebuilt Windows installation as a guided app, engine and Standard/Fast setup with one terms review and clear progress.
- Added automatic storage and output locations, computer/space checks, verified downloads, retry/resume and a graphics readiness check.
- Added first-launch recovery and Repair installation; normal use no longer requires terminal commands, runtime folder selection or manually starting the engine.
- Preserved existing settings, enhancement files and output images during upgrades and removal.
- Fixed engine startup in folders containing non-ASCII characters.
- Kept the established image-processing recipes and conservative memory behaviour unchanged.

## 0.1.0-alpha.3

- Added Auto, Original settings and Save GPU memory controls with persistent preferences and safe idle-worker changes.
- Auto selects sequential tile processing and CPU model loading on cards with 24 GB or less. Original tile sizes, model weights and numerical options are retained.
- Qualified the conservative memory-saving path with actual service renders and constrained allocator checks on RTX 5090; other physical GPU models remain unverified.
- Kept the failed smaller-tile experiments and unverified quantized replacements out of the release.

## 0.1.0-alpha.2

- Added first-image RAM/commit checks and safer application memory budgets.
- Added Windows version/native x64 and NVIDIA driver checks, with a documented hardware qualification matrix.
- Improved settings on smaller and scaled displays, installation guidance and software interface rendering fallback.
- Smaller-memory profiles remain withheld after the Minimum candidate failed visual review.

## 0.1.0-alpha.1

- Extracted the Creative Upscaler v5 early preview into a standalone Qt Quick host.
- Preserved Standard and the preview's proven eight-step Fast recipe, including its size and Look restrictions.
- Added separate settings, authenticated local connections and owned-process shutdown.
- Removed private deployment paths and unrelated application integration.
- Added dependency locking, privacy checks, source provenance and packaging scripts.
- Published installer and portable builds with representative reference/runtime parity and installer checks.
