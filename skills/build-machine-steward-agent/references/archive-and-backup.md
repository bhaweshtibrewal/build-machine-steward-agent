# Archive and backup

Two jobs that free disk and protect the setup without risking a single file.

## Archive: copy, check, then delete

1. **Pick candidates.** Agent transcripts not changed for some days (default 2; change to fit) and media files above
   a size (default 100 MB). Never memory, notes or settings folders.
2. **Pack.** Write a list of every file: path, size, modified time and checksum. Pack them into archive parts of a
   size your store accepts.
3. **Upload** each part. After each upload, read the size and checksum back from the store and write a line marked
   checked in a manifest. A mismatch is retried once, then reported.
4. **Ask again.** Right before deleting, ask the store once more for every checked item: present, not in its bin and
   the same checksum.
5. **Delete** only files whose modified time still equals the one in the list. A file that changed stays for the
   next round.
6. **Report** disk free before and after, measured, not estimated.

Never print file contents. Never put the store's tokens in the manifest or the log.

## Backup: skill and plugin stores

1. List the stores: the user's skills folder, plugin folders, project skill folders and machine-wide instruction and
   settings files.
2. Mirror each into a bare git repository in a backup folder. The refresh reads the live folders and never writes to
   them. It is safe to run again.
3. For skills that came from an upstream repo, keep a bare mirror and update it with prune. If upstream vanishes,
   you keep its final known state.
4. An optional private remote copy pushes branches and tags only.
5. Scan every commit for secrets first. Settings files often hold tokens. A hit stops the refresh.
6. Log one line per store: refreshed, unchanged or failed.

## Restore order

1. Machine-wide instruction and settings files.
2. Plugin sources, then the plugins.
3. User skills.
4. Project skills.
5. Start a fresh session and list the loaded skills and plugins. Compare with the backup's list.

Try the restore once into a spare folder after setup, then once a quarter (default).

## Moving to a new machine

Check before wiping the old one:

1. Build a file manifest on both machines with identical skip rules (caches, trash, dependency folders) and compare
   them file by file.
2. Sort what is missing: caches, cloud placeholders that were never downloaded and phone-mounted storage.
3. List single-copy risks: unpushed commits, repos with no remote and folders with no backup.
4. List apps missing on the new machine.
5. Send commands to the old machine without quote characters, because pasted curly quotes break them.
6. Sign out of device-lock services before erasing.
