The shell is macOS zsh, not Linux bash.

- Think before you run a command. Check that every tool you use is likely to exist on this machine, and prefer simple, portable commands over clever ones.
- Quote arguments carefully, especially paths with spaces and special characters.
- Files and folders may be missing or empty. Handle that case so one problem does not stop the rest of the work.
- When a command has several steps, make sure a failure in one step does not hide the result of another.
- Do not hide errors. Read the output closely: a command can report success and still not have done what you wanted.
- Print only what was asked for, and check that the answer is complete.
