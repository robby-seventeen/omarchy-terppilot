# Marketplace submission draft

Not sent. Follows the marketplace's SUBMISSION.md as read on 2026-12-27.

Before sending: publish the repository, check that its address matches the one below and in the README, search the marketplace for the plugin ID, and read the five checklist lines. They are left unchecked because only the owner can confirm them. The form needs all five checked.

**Title:** `[Plugin]: TerpPilot Bar`

**Body:**

```markdown
### Repository URL

https://github.com/robby-seventeen/omarchy-terppilot

### Category

Widgets

### Tags

ai, bar, quickshell

### Suggest a missing tag

_No response_

### Maintainer notes

Unofficial bar widget for TerpPilot, a separate voice assistant that the user installs from its own project. The plugin never installs it.

It connects to TerpPilot's Unix socket in XDG_RUNTIME_DIR and can send only status, talk, stop, mute, type, and show. It cannot answer TerpPilot's approval questions. It makes no network requests, writes no files, and uses no sudo. Its only process launch is `terppilot --quiet`, as an argument list, when the user clicks Start. The install guide link opens in the browser on click.

Tested on Omarchy 4.6.3 with Quickshell 0.3.2.

### Submission checklist

- [ ] The repository is public and contains installation and removal instructions.
- [ ] I have documented the plugin license and any external dependencies.
- [ ] I confirm that I own or have permission to submit this plugin and its preview assets.
- [ ] The plugin does not overwrite user configuration without explicit consent.
- [ ] I understand that approval is for listing and is not a security review.
```
