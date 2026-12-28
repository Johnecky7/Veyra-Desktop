# Veyra Desktop 0.11.0

Veyra Desktop is a separate X11 login session with the Veyra top bar, dock, launcher, overview and desktop tools. It is built on XFCE session services (xfce4-session, XFWM and xfdesktop) for compatibility; it is not a new compositor or a replacement window manager yet. The normal XFCE session remains available as a fallback. This ZIP is a complete installable source package and does not require cloning a Git repository.

## Install or upgrade

The initial supported target is Ubuntu/Debian with an X11 display manager. Extract the ZIP and run the installer from a normal graphical X11 session (not as root):

```bash
cd ~/Pobrane
unzip -o veyra-shell-0.11.0.zip
cd veyra-shell-0.11.0
chmod +x install.sh
./install.sh
veyra-shell --background
```

The installer preserves existing user settings and pinned apps. It installs XFCE session components and registers `Veyra Desktop` under `/usr/share/xsessions/` (this requires your Linux password). Log out; at the login screen open the session selector and choose **Veyra Desktop**. Your usual **XFCE** session remains available if you want to switch back. Do not run `install.sh` with `sudo`; it requests elevation only for system packages and the login-session entry.

For an existing Veyra 0.9.x installation updated through Update Center, the in-app updater safely updates the shell and per-user session helpers but does not run privileged installers. After accepting the update, run this one-time command in a terminal to add Veyra Desktop to the login screen (it asks for your Linux password):

```bash
bash ~/.local/share/macdock-glass/assets/veyra-desktop/register-session.sh
```

## Public distribution

The public source repository and release channel is `Johnecky7/Veyra-Desktop`. The former `Johnecky7/Veyra` repository remains separate. Existing installations migrate from that old default channel to the public desktop repository on first launch of 0.11.0.

## GitHub Releases

The complete project is hosted in the public repository `Johnecky7/Veyra-Desktop`. Future versions are published by pushing a matching `vX.Y.Z` tag; GitHub Actions validates the source, builds the full ZIP asset and publishes the Release. The Veyra shell files and per-user session helpers update through Update Center; the session helper files are stored under the managed `assets/` tree so older 0.9.x updaters can deliver them too. Registering the new system-wide login session is a one-time privileged step (`bash ~/.local/share/macdock-glass/assets/veyra-desktop/register-session.sh`) because the updater deliberately does not execute downloaded installers as root.

## Updates inside Veyra

For the first upgrade from 0.10.0, download the public 0.11.0 ZIP and run `./install.sh` manually; the 0.10.0 build still points at the former private update channel. The 0.11.0 startup migrates that setting to the public repository. The installer also adds `playerctl` for MPRIS music controls. Later Veyra releases can be installed from Update Center.


Open **Veyra Update Center** from the top bar. Veyra checks the configured Veyra GitHub Releases channel automatically every three minutes while the shell is running. A new stable Release produces a desktop notification and a persistent **Aktualizuj** action on the top bar. Open the panel to manually check again and read the expandable release history.

When GitHub has no published Veyra releases, the panel says so clearly. If GitHub cannot be reached or access is denied, it reports that refresh failed and keeps the last successfully downloaded release history visible. A failed refresh is not reported as an empty release list.

The updater downloads only a published ZIP Release. Before changing installed files it validates the archive, checks the embedded version, compiles the Python sources and creates a rollback backup. It preserves user settings and pinned launchers.

After an update, Veyra starts an independent 20-second watchdog. A confirmation window offers **Zachowaj aktualizację** and **Przywróć kopię zapasową**. If the new shell fails to start or no confirmation is made within 20 seconds, Veyra automatically restores the previous application, mods and icons and attempts to restart the previous shell. Backups are retained in:

`~/.local/share/veyra-shell/backups/`

The updater never runs the downloaded `install.sh` and does not require root privileges to replace Veyra's user-owned files.

## Public GitHub channel

The default update channel is the public repository `Johnecky7/Veyra-Desktop`; no `gh` login is needed to download public releases. Veyra still reports network failures separately from an empty release list.

## What's new in 0.11.0

- Veyra Desktop is now listed as a separate login session; choose it at the display-manager greeter after installation.
- The session keeps XFCE's proven session manager, window manager and desktop services while Veyra provides the visible shell.
- Existing XFCE remains available as a fallback. The installer and uninstaller register/remove only Veyra's own session files.
- Manual update checks now wait behind an automatic check instead of failing with a false "already running" error; the requested release history is fetched afterward.
- GitHub API checks retry temporary failures and show clearer private-repository authentication, permission and rate-limit errors.
- Task cards now reorder according to their actual displayed order and can be dropped on the empty end of the task strip to move them to the end.
- Dragging remains threshold-based, so ordinary clicks still activate windows; workspace drops remain supported.

- Added workspace badges (`P2`, `P3`…) to cards from other desktops and an explicit empty-state label when there are no application windows.

- The bottom dock now shows the current MPRIS track instead of GPU polling; click to play/pause and right-click for track controls. The installer adds `playerctl`.
- A colored weather card can protrude slightly below the top bar. Right-click it to keep weather inline or hide it. Icons reflect snow, rain, fog, cloud, sun and thunder conditions.
- Dock icons are spaced more tightly and a short click-through app-icon bounce appears beside the pointer when launching applications.
- Low-memory mode reduces several background polling rates and caches smaller source icons. Actual RAM use depends on running applications, drivers and compositor.

## Previous update features (0.9.4)

- Clear empty state when no Veyra Release has been published yet.
- Distinguishes an empty release catalog from a failed refresh and keeps the last successful history on network/authentication errors.
- Checks for new releases every three minutes and shows a persistent top-bar update action after notification.
- Adds a 20-second post-update confirmation window with explicit keep and restore actions.
- Starts an independent rollback watchdog so the previous version is restored automatically if the new shell cannot load or is not confirmed.
- Adds tests for empty release lists, cached state handling, update confirmation and full rollback of app files, mods and icons.

## Karty otwartych okien na górnym pasku

Górny pasek pokazuje okna aplikacji ze wszystkich obszarów roboczych, nie tylko z aktywnego pulpitu. Karta okna z innego pulpitu ma mały znacznik `P2`, `P3` itd. Dzięki temu pasek nie jest pusty tylko dlatego, że aktualny pulpit nie ma własnych okien. Jeżeli nie ma żadnych okien użytkownika, pojawia się komunikat „Brak otwartych okien”.

## Przeciąganie kart okien

Karty otwartych okien na górnym pasku można przeciągać przed lub za inną kartę, aby zmienić ich kolejność. Można też upuścić kartę na pustą część paska, aby przenieść ją na koniec listy. Aby przenieść okno na inny obszar roboczy, przeciągnij jego kartę na numer odpowiedniego pulpitu w przełączniku obszarów roboczych na dolnym docku. Cel upuszczenia zostaje podświetlony. Zwykłe kliknięcie karty nadal aktywuje okno; przeciąganie rozpoczyna się dopiero po przesunięciu wskaźnika poza próg systemowy.

## Platform support

Veyra Desktop 0.11.0 initially targets Ubuntu/Debian-family distributions with XFCE components and an X11 display manager (GDM, LightDM or SDDM). Wayland is not supported by this release because the shell uses GTK3/libwnck/X11 window-management integration. Other distributions may work when the matching XFCE/X11 packages are installed, but are not the release's tested installation target.
