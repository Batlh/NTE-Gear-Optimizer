# Local comparison storage

Revision 0 · 2026-12-11 · Phase 2C-1 · Implementation contract

No inventory, network, device identifiers, calculated results or passwords.
Only the app-private user_data_dir contains comparisons.json and settings.json.
Android uses internal app storage; no storage permission is requested.

## Format and canonicalization

Current format_version is 2. File header: format_version, app_version,
data_stamp (package_id, package_sha256), records, current. Settings use the
same header plus keep_screen_on. Record header: format_version, id, name,
data_stamp, updated_utc, modified, checksum, state. IDs refer to the current
bundled catalogs; no label-based matching. Record UUIDs identify named copies.

Canonical JSON uses Unicode code-point sorted keys, separators comma and colon,
unescaped Unicode, UTF-8 without BOM and without trailing newline. No JSON
float, NaN or Infinity. Record SHA-256 excludes only its checksum field.
Checksums detect accidental/externally modified content; they are not signatures.
An invalid checksum marks a structurally valid record. Renaming, automatic
saving, loading and re-exporting preserve the marker. Only user content editing
followed by saving creates the user's own unmarked state. Editing the name or
changing the visited step alone is not content editing.

Numeric values are canonical decimal strings or null. input_status distinguishes
VALUE, EMPTY, UNKNOWN, INVALID. Invalid local drafts retain raw text (bounded to
120 characters); imports with INVALID inputs are rejected per record. Omitted
numeric keys remain absent. Settings and saved comparison records never include
last_result. Restored results are computed by the unchanged ViewModel.

Version 1 is an explicitly supported schema predecessor for migration tests,
not an old shipped export: it has the same state and header and migrates to the
version-2 canonical envelope without inferred IDs or result values. Future file
versions remain unchanged and block writes to that file, not calculations.

Maximum file size: 5 MiB. Maximum JSON depth: 20. Maximum named records: 1000.
Names: trimmed, 1–40 Unicode characters, no control characters. Import name
conflicts get numbered suffixes; existing records are never silently replaced.
Unknown additional fields are reported and discarded. Unknown game IDs or
inconsistent Character/Profile/Branch relations reject only the affected record.
Different package stamps load without blocking; the loaded view warns visibly.

## Durability and scheduling

Write temporary file, flush/fsync, preserve previous bytes in .bak via a temporary
backup, then os.replace to commit. POSIX also fsyncs the containing directory.
Interrupted temporary files are retained. Corrupt primary files are renamed with
a UTC timestamp; valid .bak is loaded, otherwise start empty with a visible notice.
One ordered worker serializes all storage actions. Autosave is coalesced after
committed edits/selection/navigation and postponed during touch/scroll/inertia.
Pause/stop completes pending writes. No filesystem operation is in the draw path.

## Shared canonical test vectors

See tests/test_c1_storage.py and the delivered synthetic example/vector files.
Canonical bytes are the interoperability contract for a future web implementation.


## Settings accessibility target

Android exposes a native semantic Button named Einstellungen, with an
accessibility click action and a touch-transparent view. Windows uses a standard
native BUTTON at the same bounds, UI Automation Name/Invoke, WS_EX_LAYERED and
WS_EX_TRANSPARENT. Its standard child window procedure is retained; only the
own parent BN_CLICKED notification is handled. The canvas remains the ordinary mouse/touch
target. No new framework, OS setting, service or privilege is introduced.
The semantic targets are checked in isolated native CI; actual screen-reader
speech and navigation still require a human assistive-technology test.

Microsoft references:
- [Layered windows and transparent hit testing](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features#layered-windows)
- [Layered child windows and compatibility manifest](https://learn.microsoft.com/en-us/windows/win32/winmsg/using-windows)
- [Standard buttons expose InvokePattern](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.invokepattern)
