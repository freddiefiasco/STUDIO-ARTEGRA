# Host strings

Every sentence follows Studio Artegra's copy policy: plain words, sentence case, say what happened and what to do.

## Names

- Artegra Enhancer (Beta)
- Version 6.0.0 Beta 1
- Redux (the API mode `standard`), Bolt (`fast`) and Turbo (`turbo`)

## Header and pages

- About · Settings · Activity · Shortcuts · Show panels / Hide panels · Back to images · Back
- Welcome to Artegra Enhancer (Beta).
- Demo: no graphics card is used.
- Made by Studio Artegra. Uses Qt under the LGPLv3. The model licences are listed in MODEL-LICENSES.md in the app folder.
- Release notes · Source on GitHub · Licences

## Updates

- Updates
- Check GitHub for a newer version. Nothing is downloaded or installed until you choose to.
- Check for updates
- Checking for updates…
- Artegra Enhancer (Beta) 6.0.0 Beta 1 is up to date.
- Artegra Enhancer (Beta) 6.0.0 Beta 1 is available. (with **Download**, which opens the release page in the browser)
- Couldn't reach GitHub. Check your connection and try again.

## Uninstall

- Uninstall Artegra Enhancer…
- Uninstall Artegra Enhancer (Beta)?
- The app closes and Windows removes it. You can keep or remove the downloaded enhancement files and your settings. Your enhanced images are never removed.
- Uninstall · Keep it
- Uninstall works in an installed copy. Use Installed apps in Windows Settings.
- The uninstaller could not start. Use Installed apps in Windows Settings to remove the app.
- Installer: Uninstall %1? Your enhanced images are never removed. Next, you can choose whether to also remove the downloaded enhancement files and your settings.
- Installer: This removes the app. Your enhanced images are never removed.
- Installer: Also remove downloaded enhancement files (about 21 GiB) · Also remove settings, logs and the app's copies of your images
- Installer: Artegra Enhancer (Beta) is still running. Close it, then try again.

## Modes

The image controls keep the enhancement tab's existing wording with the new names, for example:

- Quicker drafts. Use Redux for finals.
- Bolt upscales 2× only. Choose Redux for 4× and above.
- Bolt offers Light and Default only. Choose Redux for Strong, Heavy, Extreme or Custom.
- Bolt works on images up to about 9 MP. Choose Redux for larger images.
- Bolt upscales 2× and 4× only. Choose Redux for 6× and 8×. — v6, only while Bolt runs at 4× (engine_options.BOLT_4X_PROVEN with its rows B4-2 and B4-32; off in this build)
- Bolt works on images up to about 9 MP at 2× and about 2 MP at 4×. Choose Redux for larger images. — v6, the same condition
- Bolt needs more memory for this image than this computer has. Choose Redux, which uses a lighter setting to fit.
- Bolt needs more memory for this image than this computer has.
- Too large for Bolt on this computer: runs in Redux. · Too large for Bolt on this computer. · Images too large for Bolt run in Redux.
- Bolt is not ready yet: its files are still being checked. Try again in a moment.
- This image is too large for Bolt, so it was not upscaled. Queue it again in Redux.
- Upscale again in Redux · Try again in Redux · Mode set to Redux
- Mode set to Redux · Mode stays Redux · Images you queue next set to Redux · Images you queue next stay in Redux, with the reason: Strong, Heavy and Extreme are Redux only. · 4× and above are Redux only. · Fine-tuning is Redux only.
- 1 waiting Bolt image put in Redux: Bolt upscales 2× only, and it is back at 4×.
- Saved as name_cu2x_bolt.png

## Out of memory

- Try again with Save GPU memory (tooltip: Turns on Save GPU memory, then tries this image again)
- Try again with Save GPU memory?
- Save GPU memory uses less graphics memory, so <image> may fit. It stays on for later images, which can take longer and may differ slightly. You can change it in Settings.
- Turn on and try again · Not now
- Save GPU memory could not be turned on.

## System memory

- This upscale would need about <N> GB of memory, more than the <M> GB the app may use. Choose a smaller upscale or a smaller image.
- Uses a lighter setting to fit this computer's memory. · Uses a lighter setting at this size. · Later passes use a lighter setting at this size.
- Waiting for memory: another image is using the memory this one needs. It starts when that one finishes.
- Waiting for memory: this image needs more memory than the app may use now. Queue it again at a smaller upscale.

## Setup and errors

- Install Artegra Enhancer (Beta) · Set up Artegra Enhancer · Resume setup · Try again · Setup stopped
- Opening your workspace · Starting the image engine…
- The image engine is not running
- Your images and the waiting list are kept. Unfinished images carry on when the engine starts again.
- The image engine stopped unexpectedly. Choose Try again to start it.
- Artegra Enhancer (Beta) needs 64 GB of system memory for normal enhancement. Setup stopped before the large downloads. A larger pagefile does not replace this.
- Artegra Enhancer could not start. Run the installer again to repair it. Your images and enhancement files are kept.
- Validation and connection errors in host/config.py and host/app.py name the missing folder, incomplete runtime, stopped engine or log action.

## v6 early interface lane (27 Nov 2026)

Every figure below comes from the service's answers (`/health`, `/api/inputs`, `/api/controls`); with a figure the service
does not send, the words leave it out.

Changed (old, then new, then why):
- "over 9 MP" becomes "over 9.4 MP", and "Over 9 MP: runs in Redux" becomes "Over 9.4 MP: runs in Redux". Bolt's size
  figure is the service's (`engine.fast.max_mp`, 9.375 said to one decimal). The band's tooltip says whole MP, rounded
  down, so "over 9 MP" stays true of every image it counts.
- "N images are over 9 MP and run in Redux." becomes "N images are too large for Bolt and run in Redux." when Bolt refuses
  any of them for this computer's memory (they are not over the figure).
- Halo Reduction (beta)'s tooltip while the service does not list the switch: "Softens bright and dark outlines along
  edges. May lighten the sides of thin dark lines at 4×." becomes "Softens bright and dark outlines along edges." The
  caveat's scale is the listing's.
- "The engine is starting. The first start takes about 3 min. You can add images now." becomes "The engine is starting.
  You can add images now." when no figure is known; with the service's figure it says "about N min".
- On a card that works in smaller pieces by design (up to 24 GB on Auto), the band no longer says "2× may fail on GPU N";
  its tooltip ends with the service's card sentence.
- The import page: "PNG, JPEG, TIFF, WebP or BMP." becomes "PNG, JPEG, TIFF, WebP or BMP. Results up to 150 MP."
- When the planner refuses every image (a 32 GB PC today): "Add images to upscale more" becomes "No image is ready to
  upscale" and "Every image is too large for 2×" (short "Too large for 2×"), with the planner's own sentence in the
  tooltip and the commit's reason.
- While the host still holds the service and its answers pause: "The engine stopped." becomes "Reconnecting to the
  engine… N s" for 60 s, then "The engine stopped." with Restart engine.
- A start the service refused (models missing): "The engine stopped." becomes the service's sentence with Try again, and
  "Repair installation…" in More where a repair can run.
- Preferences > Graphics: "For 16 GB cards and very large images. Slower." becomes "For cards up to 24 GB and very large
  images. Slower." ("For smaller cards and very large images. Slower." when the service sends no figure).
- On a one-card computer the split switch is off and disabled, with "This computer has one graphics card."
- A failed image's status sentence is the service's own (`error.text`), with its advice, figures and part: "GPU 2 ran
  out of graphics memory during the detail pass." becomes, for example, "The graphics card ran out of memory. Close other
  programs that use it, then try again." or "The engine ran out of system memory (limit 29.3 GB). Close other programs,
  then try again." The cell keeps the deck's short words ("Failed: out of memory", "Failed: drive full", "Failed"),
  chosen by the service's `error.code`.
- A card that failed to start, which the service tries again by itself with no limit: "GPU 1 could not start. Retrying
  (1 of 3)." and "GPU 1 is off for this batch. GPU 2 carries on." become "GPU 1 could not start. Trying again." (short "Trying
  GPU 1 again"); the band's tooltip "GPU 1 is off for this batch. GPU 2 carries on alone." becomes "GPU 1 could not start
  and is being tried again. GPU 2 carries on alone until it starts." A count is said only with the service's `retry_limit`; "Retry" is a Never word.
- A failed image's recoveries are only the ones that change something; plain "Try again" when nothing else is left; Try
  again at the smallest scale and Use 2× are built from the service's scales, disabled with "This image is already at
  2×." at that scale.
- "Upscaling N images." is said once the service has taken the images, for the images it took.

New:
- "GPU N has G GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take longer. The time
  is not measured on such cards yet." (the service's card sentence, in the band's and the mode rows' tooltips)
- "Uses a lighter setting to fit this computer's memory." (the planner's note, in the scale line; 5.0.1's words);
  "N of M use a lighter setting to fit this computer's memory." for several images; "It uses a lighter setting to fit
  this computer's memory." when the service sends the flag without its note.
- "Lighter setting: To fit this computer's memory" (Made with)
- "Runs in Redux" (the table's cell for an image Bolt refuses for memory) and "Too large for Bolt on this computer: runs
  in Redux." (its status sentence, 5.0.1's words); "N of M too large for Bolt stay in Redux." (the mode row's line)
- "Finals." and "Drafts." alone, or with only the figures the service sent; "Not recorded" (Made with, a record with no
  scale); "JPEG" or "PNG" alone (Before's Format when the depth was not read)
- "Use both GPUs for one image is now off for the next images. Turn it on again in Preferences." (after Try again on one
  card) and "Try again on one card could not change the setting. <the service's message>"
- "N is saved as it is: its colour profile could not be read." / "N are saved as they are: their colour profiles could
  not be read." (Save copies, a copy whose colour profile could not be read)

## v6 integration (28 Nov 2026)

The changes (`v6b:integrate`), each from a service answer; old, then new, then why:
- The band's tooltip "N images are over 9 MP and run in Redux." becomes "N images are over 9.4 MP and run in Redux.": one
  figure for Bolt's size wherever the window says it, as the mode row and the table's cell say it. The service's own
  refusal sentence still says "up to about 9 MP".
- A start the service refuses for one settings group, beside images it took: "Upscaling 1 image." alone becomes
  "Upscaling 1 image. 1 could not start. <the service's sentence>"; the refused images' rows say "Not started" with the
  service's sentence until they are changed or started. A start refused whole still says the service's sentence
  alone.
- An image chosen in a mode the service says cannot be used (its files missing; not while they are checked): its row says
  "Runs in Redux", and its sentence is "Bolt can't be used, so it runs in Redux." (new).
- A Bolt image that failed because Bolt could not make it (code mode_unavailable): its first recovery is "Try again in
  Redux" (the Beta's words), not "Try again".
- Made with, new row: "Engine" with "Large-image" or "Classic" (5.0.2's "Engine: Large-image" / "Engine: Classic") for a
  run on an engine other than the arrangement's default (`/health engine.arrangement` default_engine): the Large-image
  engine under 5.0.2's arrangement, the Classic engine taking a plan instead under REPLACE, with the service's reason in
  its tooltip. A run on the default engine adds no row, so the record stays whole on a short panel.
- The import page's "Results up to 150 MP." becomes the machine class's figure from `/health limits.max_output_mp`:
  "Results up to 157 MP." on a 48 GB PC and "Results up to 213 MP." on 64 and 128 GB PCs (the Large-image engine's proven
  size, never less with more memory). A 32 GB PC keeps 150. Open: until
  5.0.2's processor check has run on a PC, its planner refuses the Large-image sizes there with the Classic engine's
  words (the largest supported output is about 150 MP, or a memory figure), so the import page's figure is the class's
  and a single image's answer can say less.

## v6 integration fix (29 Nov 2026)

The integration fix's changes (`v6b:integrate-fix`), old, then new, then why:
- Made with, on a short panel (under 600 px of panel body: 1280 x 800, 1366 x 768 and smaller): the optional rows
  (Description, Halo Reduction (beta), Matched, Lighter setting, Engine) share one line. Two or more become "Also" with
  "<n> details"; one whose words take more than a line becomes "Also" with its name ("Lighter setting", "Description").
  The tooltip and accessible name say every row as "<label>: <value>." and the engine with its reason in 5.0.2's form,
  "Engine: Classic (<the service's reason>)." A roomy panel draws each row as before (the Engine row beside any other
  optional row put "Upscale again…" under the cost band at 1280 x 800).
- The import page's "Results up to N MP." is the largest output the planner accepts on this computer now
  (`/health limits.max_output_mp`, a whole MP, with the accepted image as `limits.witness`): with a finish table, the
  machine class's proven size ("Results up to 213 MP." on 64 and 128 GB PCs, "Results up to 156 MP." on a 48 GB PC, whose
  proof is 2800 × 3500 at 4×); before 5.0.2's processor check on a PC whose processor no table covers, what runs there
  without one ("Results up to 70 MP." on a 64 GB PC, 41 on 48 GB, 175 on a 128 GB PC's cap, 11 on a 32 GB PC). It
  replaces the class figure said whatever the table ("Results up to 213 MP." stood beside a 4× of 3500 × 2188
  refused at about 86 GB on the same 64 GB PC). Each image's own answer still decides.
- A size the planner refuses that only 5.0.2's processor check could lift, on a PC whose processor no table covers yet:
  the plan card's refusal (`/api/inputs scales[s].reason`, with `scales[s].probe`) gains one sentence, and the window
  asks for the check for a size the person chose; it runs when the app is free, and the image is planned again once it
  lands (the check's finding: before, the window could never reach the check). New, after the planner's own
  sentence:
  - The app measures this computer's processor for the Large-image engine when it is free (up to about <m> minutes), and this size may fit after that.
  - The Large-image engine is still reading this computer's runtime (up to about <m> minutes after the app starts), and this size may fit after that.
  The scale stays choosable for such an image (its row says "Too large for 4×" with the sentence).
- An image queued while the check runs (or while the Large-image engine reads its runtime): its row's status says
  "Waiting for the processor check" ("Waiting for a check" where the cell is short; "Waiting for the engine" for the
  runtime read), its sentence and the status row say the service's own words (5.0.2's "Waiting for the processor check:
  … within about <m> minutes."), not a bare "Queued" (new).
- A start the service refuses for an image whose last run failed, stopped or was taken out of the batch: its row says
  "Not started" with the service's sentence, as for an image that never ran, until it is changed or started (it kept
  "Failed: out of memory", "Stopped at detail 40 %." or a bare "Not started").

## v6 integration, second attempt (29 Nov 2026)

The window's follow-ups (`v6b:integrate`, attempt 2), old, then new, then why:
- Made with, Halo Reduction (beta): "On" whenever the job's setting was on, then "On" only where the plan ran the clamp
  (a Large-image plan, or a Classic plan with `halo_fix`), else "Not applied", with the service's note as the tooltip
  ("Halo Reduction (beta) was not applied to this image: with it, the last pass needs about <N> GB of memory, more than
  this computer's limit. The image is upscaled without it." or 5.0.2's HALO_CLASSIC_NOTE). The version row's "Halo" word
  follows the same rule. (Since the memory port, the setting reads on for an image that ran without the clamp.)
- Preferences > Disk use: "The app's logs and records <N>. Your results are not counted." -> "Logs, records and the app's
  copies of your images <N>." (the state folder holds the copies of every added image and the viewer copies of results:
  PRIVACY.md).
- Preferences > Uninstall: "You choose whether the models and your settings go too." -> "You choose whether the models,
  your settings and the app's copies of your images go too." The prompt: "You can keep or remove the downloaded models and
  your settings." -> "You can keep or remove the downloaded models, your settings and the app's copies of your images."
  (the uninstaller's own option: "Also remove settings, logs and the app's copies of your images").
- Closing with a paused batch: the title "Still upscaling <n> images" -> "The batch is paused"; the message "<d> of <n>
  done. Finish in the background carries the batch on; Close keeps it paused for the next start."; the choices "Keep
  open", "Finish in the background" and "Close" (the first choice; the service keeps the pause for the next start; a
  longer label for it pushed "Keep open" out of the prompt, DRAWN-dialog-fit). Finish in the background now
  carries a paused batch on.
- Resume, for the images it could not carry on (/api/resume `not_resumed`): "<name> could not carry on after the pause:
  <the service's reason>" for one ("A paused image" when its row is not in the list), "<n> paused images could not carry on. Each row says why." for more.
- Save support details: "Diagnostic bundle saved. Review it before sharing." -> "Support details saved. Review them before
  you share them."; "The diagnostic bundle could not be saved. Choose a writable folder and try again." -> "The support
  details could not be saved. Choose a folder you can write to and try again." Said as a toast where it was asked (setup:
  under the button), never in the engine's status line; the file dialog starts in Documents with
  "artegra-support-<yyyymmdd-hhmm>.zip".
- Uninstall that cannot start: the same two sentences as before ("Uninstall works in an installed copy. Use Installed apps
  in Windows Settings." / "The uninstaller could not start. Use Installed apps in Windows Settings to remove the app."),
  now said as a toast, and Preferences opens again.
- The row menu's Remove on a row being added back by Undo: "A running image stays until it finishes or stops." -> "This
  image is being added back to the list."
- Setup's last words when the run kept or moved the output folder: "Everything is ready. Opening your workspace…" ->
  "Everything is ready. " + the notice (host/installation.py OUTPUT_KEPT or OUTPUT_MOVED). A moved folder's message is also
  said once as a toast when the window next opens (output-moved.json).
- The host's output folder check: "The output folder isn't available. Choose another save location in Settings." -> "Your
  output folder isn't available. Reconnect its drive, or choose another folder in Preferences."
- The service's refusal of a path that is not absolute: "Use a full path (using the file or folder picker.jpg)." -> "Use a
  full path, or choose the file or folder with the picker." (a stray ".jpg" since 13 Nov).
- Made with, Engine: the roomy row's tooltip says the reason as a sentence ("Bolt on the Large-image engine is not
  proven yet." from the executor's "Bolt on the Large-image engine is not proven yet"); a Large-image run under 5.0.2's
  arrangement now has 5.0.2's reason, "This size is beyond the Classic engine on this computer." The folded row keeps
  5.0.2's form, "Engine: Large-image (this size is beyond the Classic engine on this computer)."
- Made with, folded on a short panel: "Halo Reduction (beta): Not applied (its last pass did not fit this computer's
  memory)." or "... (the engine that ran this image did not apply it)."; the roomy row's tooltip is the service's note.

## v6 integration fix, second round (30 Nov 2026)

The integration fix's second round (`v6b:integrate-fix`, the integration check's findings), old, then new,
then why:
- The cost band's "<scale> may fail on GPU <n>" and its tooltip "GPU <n> has <N> GB of graphics memory free." keep their
  words, and now judge and say the free memory the next image will find (`/health engine.split.cards[i].vram_free_gb`,
  which counts this app's idle engine's memory as free), not the card's raw reading. After a run on a large card whose
  engine is still warm, the band says the cost again (a warm RTX 5090 read 17 GB raw free under the 19 GB floor
  before every run that followed another).
- Remove, from the row menu, Edit > Remove checked and the Delete key, one rule for each:
  - a paused image stays: "A paused image stays until you resume or stop the batch." (the row menu said "A running image
    stays until it finishes or stops.", and the Delete key and Remove checked removed it, so Resume then said it was no
    longer in the list);
  - a queued image stays: "A queued image stays until you take it out of the batch." (the row menu's Remove was enabled
    and did nothing);
  - Edit > Remove checked with only images that stay checked: that image's reason (was "Check the images to remove.
    Running images stay.", which stays for nothing checked); the Delete key then says the reason as a toast (was nothing).
- The service's answer to removing an image a job still holds (`DELETE /api/inputs/<id>`, new: 409 `image_in_batch`): "A
  paused image stays until you resume or stop the batch." or "This image is in the batch. Take it out of the batch or let
  it finish first." The window says it as a toast, and the row comes back.
- An engine that closed when its Windows Job reached its memory limit in this pass (the integration's walk at a
  32 GB PC's cap): "The engine closed unexpectedly during pass <k> of <n> (exit code <code>). It is restarted for the next
  image." -> "The engine closed when it reached its memory limit (<N> GB)." ("The Large-image engine ..." for a
  Large-image pass; " in pass <k> of <n>" before the full stop when there are several), then "Try a smaller upscale." or,
  at the smallest scale, "This size may be too large for this computer's memory." Its code is `ram_oom`, so the row says
  "Failed: out of memory" and offers the smaller upscale where there is one. The exit code stays in the log. A crash far
  from the limit keeps the old sentence.

## Turbo, the third mode (v6, 30 Nov 2026, turbo:impl)

Turbo's words, in the service and the window. 6.0.0-beta.1 offers Turbo by the maintainer's ruling (the rulings record in engine/proof_gates.py
grants TURBO_PROVEN; its proof rows PT1-PT6 stay recorded as they read: PT1 and PT2 passed, PT3-PT6 did not), so
every sentence below reaches a person except the first, which a build without the ruling still says. The API id stays
`turbo`; the words say "Turbo", never "Turbo mode".
- Turbo is not available in this build. (every Turbo request while it is off; not said in 6.0.0-beta.1)
- The mode row: "Large batches. Small texture shifts." Its tooltip: "Drafts and large batches. Fastest; small texture and
  colour differences." and "2× only. Default Look."; a result is saved as name_cu2x_turbo.png, in Drafts as Bolt's are.
- Turbo upscales 2× only. Use Redux for larger sizes.
- Turbo works at Default only. Choose Default, or use Bolt or Redux for this Look.
- Turbo has been tested on images up to 2800 × 3500 px (about 9.8 MP). Use Redux for larger images. (on every computer,
  for an image above the size its proof PT4 tests; the figure is the one the row says, "Over 9.8 MP: runs in Redux".
  turbo:impl-fix, 30 Nov 2026, with Turbo's own plan, render cap and memory term: was "Turbo works on images up to about
  7.7 MP. Use Redux for larger images, or reduce the image first." and "Turbo has been tested on images up to about 7.7 MP
  (3500 × 2188 px). Use Bolt or Redux for this one.")
- Turbo needs about <N> GB of memory for this image, more than this computer can give it. Choose Redux, which uses a lighter
  setting to fit. · Turbo needs about <N> GB of memory for this image, more than this computer can give it. (<N> is
  Turbo's own plan's figure, never Redux's lighter one)
- Too large for Turbo on this computer: runs in Redux. · Too large for Turbo on this computer. · Too large for Turbo
- Turbo runs on the Classic engine only, so it cannot be used with the Large-image engine. (developer builds' force switch)
- Turbo cannot be used: a file it needs cannot be read. · Turbo cannot be used: a file it needs cannot be read. Choose
  Redux or Bolt. · Checking the files Turbo needs. · Turbo is not ready yet: its files are still being checked. Try again
  in a moment. · Turbo is not in this version. · Turbo is not available. Choose Redux or Bolt.
- This image is too large for Turbo, so it was not upscaled. Queue it again in Redux. · Turbo is not available, so this
  image was not upscaled. Queue it again in Redux.
- Halo Reduction (beta) was not applied to this image: it has not been tested with Turbo yet. Upscale it in Redux or Bolt
  to use it. (until Turbo's own halo row, PT3-H, passes)
- Choose a mode: Redux, Bolt or Turbo. (a mode the service does not know, while Turbo is on; "Choose a mode: Redux or Bolt."
  while it is off)

## Halo Reduction (beta), the switch (6.0)

The switch, under the mode rows and under a mode's own header (ui/qml/screens/Panel.qml, logic.js):
- Halo Reduction (beta) — the switch; on a queued row and in the record: "Halo Reduction (beta) on"
- Softens light and dark outlines at edges. — its line; "May lighten thin dark lines from 4×." when a checked image is
  at the caveat's scale or above; "On for <n> of the <m> checked images." when mixed
- Softens bright and dark outlines along edges. May lighten the sides of thin dark lines at 4×. — its tooltip; "A click
  turns it on for all <n>." when mixed
- Not tested with Turbo yet. — the switch's reason when every image it would change is in Turbo; "Off for <n> Turbo
  images: not tested." when some are; tooltip: "Halo Reduction (beta) has not been tested with Turbo yet, so Turbo images
  run without it. Use Redux or Bolt for it."
- This engine can't reduce halos yet. — the reason while the service does not list the setting
- Halo Reduction (beta): Not applied (<reason>). — the Made with record after a run the service withheld it from

## v6 QA fix (30 Nov 2026)

The QA fix's first round (`v6b:qa-fix-1`: v6b:qa-1's findings and the three hunts' findings), old, then new, then
why:
- A start the engine did not answer (not reached, or no answer in 30 s) waits for it: its rows say "Waiting for the
  engine" (was "Not started", with "The engine is not answering."), and the toast says "<N> images wait for the engine." or
  "1 image waits for the engine." (with the images the service took first: "Upscaling <N> images. <M> wait for the
  engine."); Activity has the same line. Once the engine answers the start is posted again; only after three posts with
  no answer is it said as not started.
- A removal the engine did not get, in Activity: "The engine did not get a removal. It is sent again when the
  engine answers." (was nothing).
- Try again using less memory while other images of the batch run: disabled, with "Use less memory can be turned
  on once the other images in this batch finish."; a change the service refuses: "Use less memory could not be turned on.
  <service's sentence>" -> "Use less memory could not be turned on, so the image was not queued again. <service's
  sentence>" (the image was queued again at its old settings and failed again).
- An engine failure (code `engine`): Try again, then "Try again using less memory" and "Try again on one card" (two
  cards) in the status row's menu and the row menu (was Try again alone). Every failed row's menu now also has "Save
  support details…" and "Open logs" (the status row's menu had them).
- A start the service refused: the row's word names the reason by the refusal's code: "Not started" -> "Not
  started: can't save" (`bad_output_dir`), "Not started: too large" (`plan_refused`), "Not started: no answer" (no answer
  after the posts again); any other code "Not started". The service's sentence stays the row's tooltip and Activity's line.
  A folder refusal's row menu has "Choose another folder…"; once chosen, the toast says "The folder for results is now
  <folder>." The toast holds three lines (was two), and a folder over 60 characters in it is said short: its drive (or
  server and share), "…" and its last two folders; the row and Activity keep it whole. The batch summary counts such an
  image: "1 done." -> "1 done, 1 not started." (short form "1 done, 1 not started").
- The record's Match earlier results row: "Matched: Match earlier results on" -> "Match earlier results: On", and
  only for a run the service froze with it on; never for a Bolt draft or a run that is not frozen, whatever Preferences
  say now (it followed the Preferences switch).
- The cost band while the service holds the queue for its processor check: "About <time> left" / "Done around
  <clock>" -> "Waiting for the processor check" (short "Waiting for a check") over "Time known when it ends" (short "Time not
  known yet"), with the service's sentence ("Waiting for the processor check: … within about <m> minutes.") in its
  tooltip; the queued rows have no time while it holds them.
- Show file on a result that was moved, renamed or deleted: nothing -> "Could not open the file location.
  <service's sentence>" (for example "That file or folder no longer exists."), in a toast and in Activity, with the
  service's log reference in Activity.
- Bolt at 4x (INT-B4X, dormant until BOLT_4X_PROVEN): an image Bolt refuses at 4x for its size says "Over <max_mp_4x> MP:
  runs in Redux" (2.3 MP today) before the start; at 2x, Bolt's 2x figure as before.

## Window copy (v6, 29 Nov 2026, merged by v6b:integrate)

New or changed in the window:
- Undo of Remove: the rows read "Adding back" ("Adding the image back to the list.") until the service answers; then
  "Restored <n> images." or "<name> keeps its settings." / "<n> images keep their settings."
- Preferences > Graphics: "Graphics memory changes when no image is upscaling. Other changes apply to the next image a
  card starts." Saving during a batch: "Preferences saved. Graphics memory changes when the current images finish."; once
  applied: "Graphics memory is now set to <Auto | Original settings | Use less memory>."; if refused: "Graphics memory
  could not be changed. <the service's sentence>"
- The service's spill warning in the window: the row's word "May run slowly", the cost band "May run slowly: low
  graphics memory" or "<n> images may run slowly", the low-memory band "<scale> may run slowly on GPU <n>", and Activity
  "<name>: <the service's note>".

Copy added:
- Save copies: "Saving <n> copies…", "Saving <n> more copies after the ones being saved."; closing meanwhile: "Copies are
  still being saved", "<n> copies are not saved yet. Closing now stops them." or "Copies are still being saved. Closing
  now stops them.", with "Close anyway" and "Keep open".
- Presets: "Restored the preset <name>." (Undo of a removed preset).
- The moved note "Scale set to 2× for Bolt." now also for an edit with Redux and Bolt images checked.

## Memory on 32 GB PCs and a fresh engine per image (v6, 28 Nov 2026)

The classic engine's memory figures are measured on 64 GB and 128 GB PCs; small jobs measured above them. On a computer whose memory cap is under the measured small-job peak (in practice a 32 GB PC), each scale it accepts carries this warning (code small_pc), shown in the mode rows' tooltips with the small-card sentence, until its rows are measured. On 32 GB and 48 GB PCs a classic image that would start in an engine still holding the last image's models starts in a fresh engine.

- This computer may run short of memory for this upscale: memory use on 32 GB PCs is not measured yet.
- Starting a fresh engine on GPU N for this image: a warm engine would need more memory than this computer allows — (log)

## Engines (5.0.2)

5.0.2 has two engines. The Classic engine is the engine from 5.0.1. It runs every plan it can run on this computer with 5.0.1's graphs, which the identity tests check byte for byte; for the change to large Protect passes, see the release notes. The Large-image engine runs only sizes the Classic engine cannot run here. Every plan and result names its engine. The copy gives measured facts only: which engine, the estimated time, the output size, the disk space needed and the memory class. It never claims more than those facts. Lines marked (log) appear in Activity and the log only.

### Plan card, queue row and caption

- Engine: Classic
- Engine: Large-image (this size is beyond the Classic engine on this computer)
- Engine: Large-image (developer comparison run) — developer builds only
- Engine: Large-image — v6, once its proof turns the REPLACE switch on: the Large-image engine running a plan the Classic engine also makes (the same stages and settings)
- Includes the edge-halo fix; the Classic engine keeps 5.0.1's look. — only for a plan whose finish carries a ported halo fix; none does in this build, so no plan card shows it
- about <N> GB free disk space for the work files
- Memory class: <48, 64 or 128 GB> PC
- Classic — the queue row's tag beside the size, for example "Becomes 7,000 × 4,376 px, Classic"; the row drops the tag, the last field of its line, where it has no room, and the plan card and the caption name the engine in full
- Large-image — the queue row's tag, for example "Becomes 28,000 × 17,504 px, Large-image"; dropped as above where the row has no room
- Classic engine — on a result's caption
- Large-image engine — on a result's caption

### Large-image plans the engine refuses

These are the Large-image planner's reasons. When it refuses a size, the app shows the Classic engine's own refusal instead, as in 5.0.1.

- The Large-image engine upscales by 2×, 4×, 6× or 8× only, so it cannot upscale this <W> × <H> px image by <F>×.
- Bolt is not available for the Large-image engine in this version. Choose Redux to make <W> × <H> px. — Bolt while banded Bolt is not proven, or when the installed Fast recipe is not the one the Large-image graph makes
- This <W> × <H> px image is outside the sizes the Large-image engine supports. — without 5.0.1's plan (with it, 5.0.1's own reason stands)
- <F>× would make <W> × <H> px, over the Large-image engine's <32,000> px limit for the longest side.
- The Large-image engine cannot make <W> × <H> px on this computer: it needs a computer with at least 48 GB of memory.
- The Large-image engine has not yet been measured for <a or an> <N> MP result on a <M> GB computer, so it cannot make <W> × <H> px here.
- The Large-image engine cannot make <W> × <H> px: the image is too small for it. — a render no larger than one 1,024 px window
- This image needs about <N> GB of memory with the Large-image engine to make <W> × <H> px, more than the <M> GB it may use on this computer. — <N> is the planned need rounded up and <M> the memory cap less the 1 GB the engine keeps spare, rounded down (the figure admission compares with), so <N> always reads more than <M>
- This developer comparison run needs about <N> GB of memory with the Large-image engine to make <W> × <H> px, more than the <M> GB it may use on this computer. — developer builds only; <N> and <M> as in the line above
- The Large-image engine cannot make <W> × <H> px on this computer: this computer's processor has not been measured for the Large-image engine yet, so it can finish a pass of up to <N> MP here, and this image needs <a or an> <M> MP pass. — when no G1 table applies to this computer (the start-up probe has not measured its processor yet, or could not), so that each pass runs 5.0.1's whole finish (up to 300 MP)
- This image is too tall and narrow for the Large-image engine: <W> × <H> px is more than <N> times taller than wide.
- Bolt upscales 2× only. Choose Redux to make <W> × <H> px with the Large-image engine. — a Bolt Large-image plan (developer builds only, until banded Bolt is proven)
- Bolt works on images up to about 9 MP. Choose Redux to make <W> × <H> px with the Large-image engine. — the same

### Large-image passes

- Pass <N> of <M> · Large-image engine
- Pass <N> of <M> started (Large-image engine<, part A or B>) — (log)
- Pass <N> of <M> sent to the engine (Large-image) — (log)
- Pass <N> of <M>: the finish runs in a fresh engine process — (log)
- Pass <N> of <M> finished in <S> s — (log)
- Upscaled <name> in <S> s — (log)
- The Large-image engine is not installed correctly, so this image was not upscaled. Choose Repair installation in Settings.
- The work files for this image are missing. Add the image again and start a new upscale.
- An intermediate result has an unexpected size, so this image was stopped.
- This image was stopped because of an internal size mismatch. Details are in the log.
- The Large-image engine's result for pass <N> of <M> is missing or has the wrong size, so this image was stopped.
- The Large-image engine could not be restarted for the last step of this pass.
- The Large-image engine could not start pass <N> of <M> because part of it is missing. Details are in the log.
- The Large-image engine stopped answering at the start of pass <N> of <M>.
- <The Large-image engine> stopped with an error< in pass N of M>. Details are in the log. — a Large-image pass's engine error (a Classic pass keeps 5.0.1's "The engine ...")
- <The Large-image engine> ran out of system memory (limit <N> GB)< in pass N of M>. <Try a smaller upscale. or Close other programs, then try again.> — the same (the space before GB is a no-break space, as in the code)
- <The Large-image engine> stopped< in pass N of M> unexpectedly. — the same
- The finished image is missing or damaged in the work folder, so it could not be saved.
- The finished image has an unexpected size, so it was not saved.

### Large-image admission, split finish and resume (5.0.2 build wave 1)

Graphics-card admission, the memory check across a split finish, and resuming a pass from its saved first part.

- The Large-image engine runs only on graphics cards with <N> GB of memory or more. — refused before the start (<N> is 12 until the 8 GB cards are measured), then the size line under build wave 2 below
- The Large-image engine has not yet been measured on <M> GB graphics cards. — refused before the start (8, 10 and 11 GB cards until the 8 GB emulation passes), then the size line under build wave 2 below
- This image's Large-image plan was made by another version of the app, and this version cannot make it. Queue the image again.
- The Large-image engine did not give its memory back when it was restarted for the last step of pass <N> of <M>, so this image was stopped.
- The saved first part of pass <N> of <M> could not be used (<why>), so the pass is made again from its start. — the image's line and the log; <why> is one of the twelve reasons that follow, in the order the record is checked (<role> is creative, structure, init, protect or release)
- its record is damaged — a reason of the line above
- it was written by another version of the app — a reason of the line above
- it belongs to another pass — a reason of the line above
- it was made with other Large-image engine settings — a reason of the line above
- its sizes are not this pass's — a reason of the line above
- it was made by another build of the Large-image engine — a reason of the line above
- it was made with other settings, another card setup or another build — a reason of the line above
- it does not hold every part needed — a reason of the line above
- its input does not match — a reason of the line above
- its input is missing or damaged — a reason of the line above
- its <role> part is missing or damaged — a reason of the line above
- its <role> part does not match — a reason of the line above
- Pass <N> of <M> goes on from its saved first part — (log)
- Pass <N> of <M>: memory across the split finish — (log)
- Pass <N> of <M>: the memory the engine gave back could not be measured — (log)
- The split record could not be stored: <reason> — (log)
- The live preview picture could not be made for this pass: <reason> — (log)
- <name> uses the Large-image engine, so Speed up upscaling is not used for it — (log)

### Large-image admission and start-up (5.0.2 build wave 2)

Every Large-image refusal names the size it refuses. The physical-memory lines count the Large-image work files that sit in the computer's memory while the image runs.

- <An or A> <W> × <H> px result needs the Large-image engine on this computer. — after a graphics-card refusal above (8, 10 and 11 GB cards; cards under 8 GB)
- This developer comparison run makes <a or an> <W> × <H> px result with the Large-image engine. — the same, for a developer comparison run (developer builds only)
- <A or An> <M> GB graphics card can render up to <L> MP with the Large-image engine; <a or an> <W> × <H> px result needs <R> MP. — refused before the start, then one of the two lines that follow the next one
- <An or A> <W> × <H> px result needs about <N> GB of graphics memory with the Large-image engine; <this card has or the largest graphics card in use has> <M> GB. — refused before the start
- A smaller image fits this card at <F>× with the <Classic or Large-image> engine: up to a result of about <W> × <H> px. — after a Large-image graphics-memory refusal
- No smaller image of this shape fits this card at <F>× with either engine. — after a Large-image graphics-memory refusal when no smaller size fits
- The Classic engine accepts a smaller image, up to a result of about <W> × <H> px, but it may run slowly: it does not fit the card's graphics memory. — after the line above, when the Classic engine accepts a smaller image of the same shape that does not fit the card (cards of 24 GB or less)
- Waiting for memory: the <W> × <H> px result needs about <N> GB of free system memory (RAM) to start, counting its Large-image work files. Close other memory-heavy apps.
- Waiting for memory: another image is using the system memory (RAM) that the <W> × <H> px result needs for its Large-image work files. It starts when that one finishes.
- Waiting for memory: another image's Large-image work files are using the system memory (RAM) that the <W> × <H> px result needs. It starts when that one finishes. — a Classic engine image held beside a running Large-image image
- The <W> × <H> px result needs about <N> GB of free system memory (RAM) to start, counting its Large-image work files, more than the <F> GB this computer can free (<M> GB in all). — refused before the start; <F> is what an idle computer can free (its memory less 6 GB), rounded down, and <N> is rounded up, so <N> is always more than <F>
- Parts of the Large-image engine did not load when the engine started, so this image was not upscaled. Choose Repair installation in Settings.
- Measuring this graphics card's speed before its first image — the image's line, once for each graphics card of 24 GB or less that has not been timed
- <card name>: measuring its speed before its first image — (log)
- <card name>: <S> s per window — (log)
- The graphics card could not be timed before its first image: <reason> — (log); the image goes on at the card's listed speed
- The engine closed during the graphics card measurement. — (log, as the reason above)
- The engine stopped with an error during the graphics card measurement. — (log, as the reason above)
- The graphics card measurement took too long and was stopped. — (log, as the reason above)
- The card timing could not be read: <reason> — (log)
- The graphics card timing could not be saved: <reason> — (log)
- The viewer copy of a Large-image result could not be made: <reason> — (log)
- The viewer copy of a Large-image result could not be made again: its own picture files are gone from the work folder and the viewer folder — (log)
- <file> belongs to a Large-image result; it is never decoded whole — (log)

### Classic graphics-memory note (5.0.2; cards of 24 GB or less)

5.0.1 refuses no image for graphics memory, and neither does the Classic engine in 5.0.2. On a card of 24 GB or less the
protected areas are found by the step that enlarges only the masks it keeps wherever the usual step would not fit the card.
An image that still needs more graphics memory than the card has is accepted, as in 5.0.1, with this note. The window shows
it on the line under the picture while the image waits (before its plan card) and while it is queued, under the tip of
its pass bar while it runs, and the image's start writes it to the Activity log after the image's name, once. The start works the note out again for the card the image gets, so an image queued without it gets it when it starts on a card it does not fit (while a card it fits is busy, or its engine cannot start). A pass that takes far longer than expected is stopped, as in 5.0.1.
A card of more than 24 GB is not checked, as in 5.0.1.

- May run slowly: this image needs about <N> GB of graphics memory with the Classic engine; <this card has or the largest graphics card in use has> <M> GB. The part that does not fit may use shared memory. The image can then take longer than the time shown. A pass that takes far longer than expected is stopped. — the line under the picture of a waiting or queued image (with the image's other notes after it); the pass bar's tip of a running one; Activity at the image's start, after "<file name>: "

### Large-image engine errors (engine log only)

The Large-image engine's own messages when one of its steps cannot run. They are written to the engine's log and the support bundle. The person sees the app's sentence instead: "The Large-image engine stopped with an error in pass <N> of <M>. Details are in the log."

- the classic node pack (claude_creative) is not loaded in this engine
- <node> is not built in this version of the Large-image engine
- a plane (<role>) is not a tensor: <operation> is not allowed (PlaneHint)
- the Large-image engine expects the x4 model
- CUMaskUnionPlane: connect at least one mask
- CUMaskUnionPlane: masks of different sizes
- the canvas (<W> x <H> px) fits one <1024> px window; the Large-image engine does not run such canvases (the Classic engine does)
- ClaudeSpotTilesBanded: the canvas fits one window; the Large-image engine does not run such canvases (the Classic engine does)
- this VAE is not supported by the Large-image engine (it needs an image VAE such as SDXL's)
- a video VAE is not supported by the Large-image engine
- the canvas (<W> x <H> px) must be a whole multiple of <8> px
- the decoded render (<W> x <H>) is not the output (<W> x <H>) times one supersample >= 1
- the hint plane is <W> x <H> px, the canvas <W> x <H>: the Large-image engine never resamples a hint
- ControlNet hint resampling <method> is not supported by the Large-image engine
- ControlNets that preprocess their hint are not supported by the Large-image engine
- the hint must be a plane (PLANE) from the Large-image engine
- a ControlNet hint plane has 1 or 3 channels (got <n>)
- a ControlNet hint plane is u8 or f32 (got <type>)
- a ControlNet hint plane is not a tensor: <operation> is not allowed (PlaneHint)
- a ControlNet hint plane is not a tensor (PlaneHint)
- a hint plane is read only as hint[..., y0:y1, x0:x1] (PlaneHint)
- hint window <y0>:<y1>, <x0>:<x1> outside a <W> x <H> plane
- ClaudeSpotTilesBanded: the ControlNet hint must be a plane (CUControlNetApplyPlane)
- ClaudeSpotTilesBanded splits the windows statically between cards (balance static)
- ClaudeSpotTilesBanded: a latent pixel got no window in this evaluation (wsum min <value>)
- ClaudeSpotTilesBanded brownian_cache must be 1 to 45 (got <value>)
- the Brownian cache cap was proven with torchsde <version>; this engine has <version>
- this torchsde is not the one the Brownian cache cap was proven with
- the Brownian cache cap could not be installed: another noise sampler patch is active
- the Brownian tree was queried before its cache could be capped
- brownian_cache must be 1 to <44> to install a cap (got <value>)
- ClaudeSpotTiles weights must be numbers separated by commas (got <text>)
- ClaudeSpotTiles weights list <n> values for <m> graphics cards
- ClaudeSpotTiles: <n> window group(s) were not evaluated
- ClaudeSpotTiles batch_windows must be >= 1 (got <value>)
- ClaudeSpotTiles balance must be auto, queue or static (got <value>)
- ClaudeSpotTiles seam_overlap must be between 0 and a quarter of the window, <n> latent px (got <value>)
- ClaudeSpotTiles seam_dual must be >= 0 (got <value>)
- ClaudeSpotTiles <pag_end or cfg_end> must be between 0 and 1 (got <value>)
- ClaudeSpotTiles: ControlNets with VAE-encoded hints or extra concat are not supported
- ClaudeSpotTiles: the ControlNet has no clone on <device>; put MultiGPU_WorkUnits after ClaudeSpotTiles so ComfyUI prepares one per card
- static_split needs at least one device
- device weights must be non-negative numbers with a positive sum (got <weights>)
- unknown balance mode <mode>
- CUEncodePlane needs an RGB canvas plane
- encode_state must be one of <states> (got <value>)
- a canvas plane holds one image
- a canvas plane window narrows rows (2) or columns (3), not <dims>
- CUDecodePlane needs the stage plane folder
- CUDecodePlane role must be creative or structure (got <value>)
- CUDecodePlane decodes one image latent
- CUDecodePlane wrote <n> of <m> rows
- decode tile row <n> needs rows <a>-<b>, over the <m>-row buffer
- a decoded tile of <size> px for a latent tile of <size>
- decode rows <a>-<b> taken out of order (next <n>, released <m>)
- decode rows out of order
- CUCannyPlane needs the stage plane folder
- CUCannyPlane needs an RGB canvas plane
- CUSam3DetectLean needs an RGB input plane
- CUSam3DetectLean needs its plane folder
- the classic node pack in this engine has no lean SAM node (ClaudeSAM3DetectLean)
- the lean SAM node gave masks of <shape>, expected (1, <H>, <W>)
- the banded finish cannot run here (<reason>); the whole finish runs only up to <300> MP
- the banded finish makes the 8-bit product finish only — a reason of the line above
- the G1 table was measured on another environment (<library, processor or capability keys>) — a reason of the line above
- no G1 table — a reason of the line above
- the banded finish is not built in this version; the whole finish runs only up to <300> MP
- this build makes the finish variant bxf-1 only (got <variant>)
- CUFinishBanded: smooth_hi must be > smooth_lo
- the banded finish cannot run on this computer (<reason>), and this plan counted only the banded finish — a plan that counted the banded finish never runs the whole one
- numpy <version> has no <helper>: exact selection cannot use numpy's own arithmetic — a reason of the lines above
- CUFinishBanded: band_gb must be one of <2, 3, 6> GiB (got <value>)
- CUFinishBanded: processes must be one of <1, 2, 4> (got <value>)
- CUFinishBanded: finish_tier must be one of <ladder, bxf, tier3> (got <value>)
- the tile ControlNet hint has no canvas plane beside it (canvas.plane in the stage plane folder), so its memory format cannot be read
- a canvas plane is u8 or f32 (got <type>)

### Engine start and the start-up probe (5.0.2 build wave 2)

Every engine loads both node packs. The engine's start check stays the Classic one, so the three engine lines are written to the Activity log only, and a Classic engine image is never stopped by them. The start-up probe (engine/bxf/selfprobe.py) runs only on a computer whose processor no table in the app covers, before its first Large-image image, and that image waits for it. It runs on the processor at below-normal priority, never beside a running image, and the service stops it at its own deadline. On our test PC's processor it took 1,338 s for the 4× plan of a 3500 × 2188 render and 1,510 s for its 8× plan on a 128 GB PC; a slower processor takes longer. The lines that start with "selfprobe:", with their reasons, are its error output: the service writes them to the log, and the person sees the service's own sentences, which are listed with the service's other lines.

- The Large-image engine parts on <engine> could not be checked: <reason> — (log)
- The engine on <engine> lacks Large-image engine parts; it runs Classic engine images only — (log)
- The Large-image engine parts on <engine> do not take every input its graphs send — (log)
- selfprobe: <reason>; no table was written — the probe's error output, with one of the two reasons that follow
- the self-probe ran out of time after <n> s (limit <limit> s) — a reason of the line above
- the probe needs about <N> GiB at <W> px (<rows> rows), over the cap of <cap> GiB — a reason of the line above
- selfprobe: the probe failed (<error type>: <error>); no table was written
- selfprobe: --width must be a positive number of pixels
- selfprobe: --band-gb must be a registered band budget (2, 3 or 6 GiB)
- Waiting for the Large-image engine to read its runtime. — the image's line, at a first start only. In the lines below, <N> minutes reads "1 minute" when <N> is 1
- Waiting for the processor check: the Large-image engine first measures this computer's processor. It ends within about <N> minutes. — the image's line, for an image the running check serves
- Waiting for the processor check: the Large-image engine first measures this computer's processor, when the images before it are done. The check itself takes up to about <N> minutes. — the image's line, while images before it run
- Waiting for the processor check: the Large-image engine is measuring this computer's processor, and no image starts until it ends, within about <N> minutes. — the line of every other queued image while the check runs, Classic ones included
- The app measures this computer's processor for the Large-image engine when it is free (up to about <N> minutes); then queue the image again. — added to a refusal that the check can lift
- The protected-area preview cannot run while the app measures this computer's processor for the Large-image engine. Try again in about <N> minutes. — a protected-area preview's refusal while the processor check runs (5.0.2 build wave 4)
- The Large-image engine is still reading this computer's runtime (up to about <N> minutes after the app starts); then queue the image again. — added to a refusal made before the runtime was read, at a first start
- The app measures this computer's processor for the Large-image engine when it is free (up to about <N> minutes), and this size may fit after that. — added to a plan card's refusal (/api/inputs scales) that the check can lift; the window asks for the check when the size is chosen
- The Large-image engine is still reading this computer's runtime (up to about <N> minutes after the app starts), and this size may fit after that. — the same, before the runtime was read, at a first start
- Read the Large-image engine runtime — (log)
- Large-image finish table: <its source, or none applies (whole finish)> — (log)
- The Large-image finish table changed each time it was read; its images use the whole finish for now — (log, a warning; the next read of the table counts it again)
- The Large-image engine could not read its runtime; its images use the whole finish for now — (log)
- Measuring how this computer's processor runs the Large-image finish — (log)
- This computer's processor was measured for the Large-image finish — (log)
- The processor check was stopped because the app is closing — (log)
- The processor check for the Large-image engine could not run — (log)
- The processor check for the Large-image engine did not complete (<reason>). Large-image images on this computer use the whole finish for now. — (log, a warning), with one of the four reasons that follow
- it did not finish in time — a reason of the line above
- there was not enough free memory for it — a reason of the line above
- it stopped with an error — a reason of the line above
- its result does not match this computer — a reason of the line above

### Large-image passes in a fresh engine, the finish record and kept planes (5.0.2 build wave 3)

A Large-image pass after the first starts in a fresh engine process, and so does a pass whose engine was started with another
of this computer's finish tables; the estimated time counts each restart. After each pass the finish record is checked
against the passes the plan counted whole.

- Pass <N> of <M> starts in a fresh engine process — (log)
- Pass <N> of <M> starts in an engine that loads this computer's Large-image finish table — (log)
- Pass <N> of <M>: memory across the restart before the pass — (log)
- The restart record could not be stored: <reason> — (log)
- The Large-image engine could not be restarted before pass <N> of <M>. — also a Classic image's line, when the engine kept after a Large-image image cannot be started again before its first pass (5.0.2 build wave 4)
- The Large-image engine did not give its memory back when it was restarted before pass <N> of <M>, so this image was stopped. — also a Classic image's line, after an engine kept after a Large-image image (5.0.2 build wave 4)
- This image's Large-image plan counted this computer's processor check, which no longer applies (the app's engine or the computer changed). Queue the image again.
- Pass <N> of <M>: the finish ran parts whole that its plan did not count — (log, a warning; the image goes on: a part run whole is exact)
- The finish record could not be stored: <reason> — (log)
- The inputs of the Large-image engine parts on <engine> could not be checked: <reason> — (log)
- A queued Large-image image keeps its plan — (log)
- <name>: planned again for this computer's Large-image finish — (Activity)
- The queued Large-image images could not be planned again — (log)
- Developer build: the planes of pass <N> were kept — (log, developer builds)
- The planes of pass <N> could not be kept: <reason> — (log, developer builds)
- The kept planes could not be recorded: <reason> — (log, developer builds)
- Developer build: the stage files were kept — (log, developer builds)
- A stage file could not be kept: <reason> — (log, developer builds)
- dev_keep_planes must be true or false. — (the job request's answer, developer builds)

### The engine after a Large-image image (5.0.2 build wave 4)

An engine that was sent a Large-image image's work is stopped when that image ends, however it ends, so the next image or
protected-area preview starts in a fresh engine ("Starting the engine"); while the engine starts, the image's time left counts
the start. An engine that cannot be stopped is kept out of use until it has been closed. When the stop could not close the
engine's Windows Job either, nothing in the app can end its processes, so no engine starts on its graphics cards until the
app is restarted, and the line says to restart it. An engine that still holds an earlier
image's Large-image work when the next image starts is started again before that image's first pass, with the restart lines
of the section above, which a Classic image can then read too.

- The Large-image engine on <GPU> was stopped after its image, so the next image or preview starts in a fresh engine — (log)
- The Large-image engine on <GPU> did not give all its memory back when it was stopped after its image — (log, a warning)
- The Large-image engine on <GPU> could not be stopped after its image: <reason> — (log, an error), with the error, or the reason that follows
- not every engine process could be confirmed ended — a reason of the line above
- The Large-image engine on <GPU> could not be stopped after its image, so no other image or preview runs in it until it has been closed. — (log, an error); also the engine's problem, the line an image waiting for that engine shows after "Waiting for the engine: ", and a protected-area preview's refusal
- The Large-image engine on <GPU> could not be stopped after its image. No other image or preview runs on <GPU> until you restart Artegra Enhancer. — (log, an error) when the stop could not close the engine's Windows Job either; also the engine's problem, the line an image waiting for those cards shows after "Waiting for the engine: ", and a protected-area preview's refusal, until the app restarts
- its Large-image image ended — the reason in the engine's stop line "The engine on <GPU> stopped (<reason>)" (log)

### Halo Reduction (beta), a job setting (5.0.2) and a switch in the window (6.0)

A job may ask for Halo Reduction (beta) with the setting halo_reduction (true or false; absent is off). The Large-image
engine's last pass then runs the halo clamp; the Classic engine kept 5.0.1's finish in 5.0.2. v6: the Classic
engine's last pass runs it too (the service lists the setting only once engine_options.halo_ported() holds), so the 5.0.2
note below is never made for a v6 plan. With the setting off or absent nothing here is shown. 6.0.0-beta.1 lists it by
the maintainer's ruling (the rulings record grants HALO_REDUCTION_PORTED; its proof rows are not counted as passed), off by
default for every image and preset, and withheld for Turbo images. The window's switch is listed under "Halo Reduction (beta), the switch (6.0)" above.


- Halo Reduction (beta) is on or off: set halo_reduction to true or false. — a setting that is neither, refused at submit
- Halo Reduction (beta) runs on the Large-image engine only in this version. This image uses the Classic engine, so its finish is 5.0.1's. — the image's note (5.0.2; never made in v6, kept for records 5.0.2 wrote)
- Halo Reduction (beta) was not applied to this image: with it, the last pass needs about <N> GB of memory, more than this computer's limit. The image is upscaled without it. — v6, the image's note where the clamp does not fit the Classic engine's last pass
- This image was stopped because its plan names Halo Reduction (beta) without its last pass. Details are in the log. — v6, a damaged plan (never made by the planner)
- Halo Reduction (beta) runs only with the banded finish, and this computer's processor has not been measured for it yet. Turn Halo Reduction off to upscale this image. — the planner's refusal (tier 3 cannot run the clamp)
- Halo Reduction (beta) runs only in the banded finish, and this pass would run the whole finish, so it was not started. Turn Halo Reduction off to upscale this image. — (engine log) the finish node's refusal, before any plane is written
- CUFinishBanded: dehalo must be one of <modes> (got <value>) — (engine log)
- CUFinishBanded: an anchor is given only with dehalo edge3f — (engine log)
- CUFinishBanded: an anchor needs anchor_factor >= 1 (got <value>) — (engine log)

### Large-image result files and viewer

- JPEG allows at most <N> px per side
- TIFF data passed 4 GiB; write it as BigTIFF — (log)
- Unknown output format <name> — (log)
- Region width and height must be 1 to <N> px
- The region is outside the image
- The viewer copy of the result could not be made: <reason> — (log)
- Temporary file <file name> could not be removed: <reason> — (log)

### Developer builds

- This developer setting is not available in this build.
- A job asked for a developer setting this build does not have — (log)
- Developer build: the Large-image engine is admitted up to the developer sizes — (log)

### Setup's memory floor (5.0.2)

Setup accepts a PC that Windows reports 31 GB of memory or more for. Below that it says the 32 GB sentence. The 48 GB sentence is shown only if the 32 GB switch is turned off, and the 64 GB sentence under Setup and errors only if both switches are off.

- Artegra Enhancer (Beta) needs 32 GB of system memory or more. A 32 GB PC makes 2× of a 1920 × 1080 image and 4× of a 960 × 540 image, at the lighter setting their size needs; larger upscales need more memory. Setup stopped before the large downloads. A larger pagefile does not replace this.

- Artegra Enhancer (Beta) needs 48 GB of system memory or more. A 48 GB PC makes 2× of 3500 × 2188 and 2800 × 3500 renders and 4× of a 1280 × 1600 image, at the lighter setting their size needs; larger upscales need more memory. Setup stopped before the large downloads. A larger pagefile does not replace this.
