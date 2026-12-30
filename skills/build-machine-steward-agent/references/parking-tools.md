# Parking a tool or connection

Removing is easy. Knowing what broke is not. Park first.

1. **Name the owner.** Find the file that sets it up. If it belongs to another project, stop and ask that project.
2. **Find its users.** Search scripts, scheduled jobs and written instructions for the name. List each hit.
3. **Judge each hit.** Does it call this connection, or reach the same service another way? Open the line to know.
4. **Save the settings** in a file only the user can read. Never print keys on screen.
5. **Prove the restore** on a copy or with a dry run. Write the one command that brings it back.
6. **Remove one item.** Check the diff holds only that item.
7. **Tell people** that open sessions keep the old list until they restart.

Stop at step 3 if any scheduled job or report still depends on it. Fix that first, with its owner.

## Installing something new

1. Get the safety check first. Ask **Supply Chain Security Analyst Agent** (`supply-chain-security-analyst-agent`) for a verdict on
   an unknown package, tool or skill. Do not run it before that.
2. Use the maker's own release page or registry entry. Pin the version.
3. Make the first run in a container or on a separate machine, with no keys and an invented task. A clean environment in a normal
   folder hides variables, but the tool can still read your files.
4. Write down the version, the source, the date and the uninstall command.
