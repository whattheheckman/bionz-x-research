# E9112 - ILCE-6100 native-debugger route: why E9111 failed, the no-power-cycle question, and what a working route needs

- **Date:** 2026-12-02.
- **Scope:** offline analysis only. No camera session, no USB, no QEMU. This record reasons about the
  native USB debugger bootstrap from the repository's own code and docs and from the hardware result in
  E9111, to answer two owner questions: (1) would re-running the E9111 install **without** the post-install
  power cycle have worked, and (2) what would it take to make the `camera_debugger.py` direction work on this
  body, given that others report running it on a Japanese-market ILCE-6100 said to share the firmware.
- **Why:** the owner wants a camera-side read/exec path to pull this body's partitions for QEMU `sony-a6100`.
  E9111 installed the a6400 payloads on this body and the daemon never came up. This record decides what is
  worth trying next instead of a blind re-install.
- **Related:** E9111 (install -> runtime failure -> rollback on this body), E9106 (read-only onboarding and
  driver-digest compatibility), E9108/E9109 (this body is a different FW 1.00 build from the E9101 dump),
  E9102 (`/usr` not writable, error 130), the Jiritsu library qualification done 2026-11-29 (this session,
  not yet its own record), `docs/NATIVE_USB_DEBUGGER.md`.
- **Inputs / tools:** `docs/NATIVE_USB_DEBUGGER.md`; `tools/setup_usb_debugger.py`,
  `tools/deploy_native_usb_debugger.py`, `tools/rollback_native_usb_debugger.py`,
  `tools/camera_debugger.py`; `src/a6400/targets/usb_debugger_compat.py`;
  `tools/research/build_native_usb_debugger.py`; `tools/native_camera/a6400_usb_debugd.c`,
  `tools/native_camera/hook/usb_debug_launcher.c`, `tools/native_camera/clean_uipc_queues.c`;
  `docs/RELATED_REPOSITORIES.md`; the E9111 record. All read at HEAD `88f091f` on branch
  `a6100-onboarding-e9106`.

## 1. How this bootstrap starts the daemon

Read from `docs/NATIVE_USB_DEBUGGER.md` (section "Deployment and approval boundary") and
`tools/research/build_native_usb_debugger.py`:

1. The one-time Senser installer writes two files to `/setting` and creates/edits `/etc/ld.so.preload` so
   it names `/setting/usb_debug_launcher.so`.
2. `/etc/ld.so.preload` is consulted by the dynamic linker (`/lib/ld-linux.so.3`) **only at process
   startup (execve)**. It injects the launcher `.so` into processes that start *after* the file is written.
3. The launcher's constructor is the only thing that forks/execs the daemon
   (`/setting/a6400_usb_debugd.elf`), once per boot, guarded by a `/tmp_bt` one-shot marker
   (doc: "The launcher starts the daemon once per boot, using `/tmp_bt` for its one-shot marker").
4. The daemon registers the userspace handler for USB feature `0x23` in Sony's `usb_extcmd` driver. Only
   then does `tools/camera_debugger.py` get answers; the client is just the host side of feature `0x23`
   / opcode `0x7a` and is identical for every body.

The build links the daemon and launcher **dynamically** against Sony's libc:
`--dynamic-linker=/lib/ld-linux.so.3`, linking `tools/sony_sysroot/lib/libc.so` (the a6400 sysroot libc,
absent from this checkout per E9103). At runtime on the camera they need `/lib/ld-linux.so.3` and
`libc.so.6` of a compatible generation. E9111 section 3 lists ~34 plain glibc/POSIX imports for the daemon
and 13 for the launcher; no versioned or Sony-specific symbol.

## 2. The no-power-cycle question: no, and strictly worse

**Re-running the E9111 install without the power cycle would not work, and could only do worse than the
run that was already done.**

- The daemon is started only by the launcher's constructor, which runs only when a process execs *after*
  `/etc/ld.so.preload` is in place (section 1, steps 2-3).
- The process that must answer feature `0x23` (the main application that owns the `usb_extcmd`
  registration) is **already running from boot**, before the install writes preload. Writing the file does
  not inject into an already-running process.
- So without a reboot the launcher never loads, the daemon never starts, and feature `0x23` is never
  registered. The SCSI result would be the same `Sense 0x5 0x20 0x0` (invalid opcode) as E9111 section 8.2,
  except reached because nothing even attempted to start the daemon.
- The power cycle is the **required trigger** for this bootstrap, not an optional or harmful step. E9111
  used the strongest possible trigger - a full reboot restarts every process and re-reads a fresh
  `ld.so.preload` - and feature `0x23` still did not register. Removing the trigger cannot help.
- There is no "start it now without rebooting" path for a first install, because that needs `exec`, which is
  exactly what the daemon provides and we do not yet have (chicken-and-egg). `upgrade_usb_debugger.py`
  swaps a daemon in with no reboot, but only when a working daemon is already running
  (doc, Protocol v2 section), so it does not help the first install.

## 3. Why E9111 failed, and what "the Japanese body works" implies

The `camera_debugger.py` client is identical for everyone; a body on which others "run the mod loader with
that file" is a body whose **daemon registers feature `0x23`**. The difference between that body and this
one is entirely the on-camera daemon and how it launches - not the client, and not the `setup` onboarding
branch (which is already moot here, section 5).

E9111 section 8.2's leading, unconfirmed hypothesis is that the preloaded `.so` fails to initialize on this
body because its libc differs from what the a6400 payloads were linked against. Two facts support treating
"same firmware" with suspicion:

- E9108/E9109 established that this body is a **different build** of FW 1.00 from the E9101 A6100 dump.
  "FW 1.00" as a version string is shared; the libc need not be byte-identical.
- This body's `libc.so.6` / `ld-linux.so.3` were never readable (E9106/E9102: error 130 or 0 bytes), so
  neither "matches the a6400 libc" nor "differs from it" has been shown. It is unknown.

A second unconfirmed possibility (E9111 section 8.2) is that this body does not honor `/etc/ld.so.preload`
the way the mechanism assumes. Both hypotheses are independent of the power cycle.

## 4. What a working debugger route on this body would need

In rough order of effort:

1. **The Japanese body's exact daemon + launcher and its launch method.** Fastest comparison, since the
   client is already in-repo. Requires a link to their source or release; not currently in hand.
   `docs/RELATED_REPOSITORIES.md` lists `DevCrashDay/a6400` (the a6400 preload-hook lineage these payloads
   come from) and `YuuLuo/a7c2-service-preload` (service-session temporary-loader execution), but no
   A6100-specific debugger.
2. **A daemon that does not depend on the unknown libc** - a static or raw-syscall build. The repo already
   issues raw `svc 0` syscalls (`tools/native_camera/clean_uipc_queues.c`) and the daemon already calls
   some operations via `syscall(...)` (`tools/native_camera/a6400_usb_debugd.c`), so a libc-free daemon is
   feasible in-style. This removes the libc hypothesis for the **daemon**. It does **not** remove it for the
   **launcher**, which is a `.so` the camera's own dynamic linker loads via `ld.so.preload`; that still
   needs a reboot and still assumes this body honors preload (section 2, and the second hypothesis in
   section 3).
3. **Obtain this body's `libc.so.6` / `ld-linux.so.3`** to link against or at least to diagnose the
   mismatch. This is the real wall: every Senser path to them returned error 130 or 0 bytes. Reading them
   needs a camera-side read path, which is the thing being bootstrapped - a second chicken-and-egg.

## 5. The onboarding branch is not the blocker

The owner noted that bypassing the onboarding branch in `setup_usb_debugger` is acceptable. It is already
moot: this body is registered as `ilce_6100` (E9111), so `run_setup` no longer takes the onboarding branch -
it reaches the install path, which is how E9111 installed. The blocker is the daemon not running on this
body, not branch selection.

## 6. The alternative already half-built: Jiritsu

The Jiritsu route (its library dispatch qualified on this body's `libJiritsu.so` earlier this session, SHA-256
`dca5fa6a...`, same 18-command dispatch and `adj_cmd_set_file2` `dlopen` as the verified 6400A reference)
runs an uploaded `.so` **in-process immediately**: `im.elf` `dlopen`s `/tmp/jiritsu/libJit.so` synchronously,
with **no `/etc/ld.so.preload` and no reboot**. It therefore sidesteps *both* E9111 failure hypotheses
(preload-honoring and boot-time injection). It is a genuinely different bootstrap and, on the evidence here,
the stronger path to a camera-side read/exec. Its cost is that it writes two temporary files to the
`nflasha6` flash mount (removed afterward, as on the ILCE-6700, E9201) and so needs the owner's separate
go-ahead.

## 7. Assumptions, failures preserved, and next boundary

- **Assumption, not shown:** that this body's libc differs from the a6400 payloads' expectation. It is
  unknown (its libc was never readable). The E9111 failure is consistent with it but does not prove it.
- **Assumption, not shown:** that the Japanese body genuinely shares this body's libc/build. "Same
  firmware" is the owner's report at the version-string level only.
- **Preserved failure:** E9111 - the a6400 payloads install and read back cleanly on this body but the
  daemon does not register feature `0x23` after a reboot (`Sense 0x5 0x20 0x0`); rolled back cleanly.
- **This record demonstrates nothing on hardware.** It is reasoning from code, docs and the E9111 result.
- **Next boundary (decision, not an action):** either (a) obtain the Japanese body's daemon/launcher and
  launch method and compare, (b) pursue the Jiritsu in-process route for a read/exec path (separate owner
  go-ahead; writes two temp files to `nflasha6`), or (c) attempt a libc-free daemon build - but (c) still
  needs a trigger for the launcher and still assumes preload is honored, so it is weaker than (b) until the
  preload question is settled. A blind re-install of the same a6400 binaries is explicitly **not** a next
  step; it would repeat E9111.
