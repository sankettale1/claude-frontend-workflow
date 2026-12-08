# Contributing

Thanks for helping improve the `/frontend` workflow.

## Set up

1. Clone the repository. No packages to install: the scripts use the Python and Node standard libraries.
2. Optional: install Pillow (`pip install pillow`) to test the tolerant image diff. Without it, the image-diff tests are skipped.
3. Run the tests from the repository root:

   ```bash
   python3 -m unittest discover -s tests -v
   ```

## Making a change

- Keep scripts in `.claude/skills/frontend/scripts/` standard-library only.
- Every script that writes files must support a dry run, or make its writes obvious in its output.
- Add a test in `tests/test_workflow.py` for each bug you fix. Use a temporary folder for any project fixture, and never touch a real project.
- Update `README.md` when a command, option, config key or output path changes.
- If you change `SKILL.md`, check that every script it names still exists (the test suite checks the installed copy, not the text, so review this by hand).

## Commit messages

Use a short imperative subject, and explain the why in the body. End AI-assisted commits with a `Co-Authored-By` line for the tool used.

## Reviews

Every change needs the test suite passing, and a reviewer who has run `/frontend` on at least one real component, or an explanation of why that was not possible.

## Security

Never commit Figma tokens, site credentials or local paths. Tokens are read from environment variables. Report security problems privately to the maintainer rather than in a public issue.

## AI disclosure

If a change was drafted with an AI tool, say so in the pull request, and confirm that a person has read and tested every line.
