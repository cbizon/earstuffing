---
name: inbox
description: Show what's new in earstuffing since the last review (replies to voice notes, new episodes, notes still awaiting a reply) and discuss those papers in one conversation.
---

Review what's new across earstuffing papers, one paper at a time. Never load several papers' files, summaries or discussion text in one step: a long run then holds every paper at once, and when one paper trips a safety filter you can't tell which.

1. List the papers without their text:
   `uv run earstuffing inbox | jq -r '.[] | "\(.number)\t\(.slug)\t\(.title)\tnew_episode=\(.new_episode)\tedited=\(.discussion_edited)\tunanswered=\(.unanswered_notes|length)"'`
   If the list is empty, say there is nothing new and stop. Show the list (number and title) before going on.

2. Start `data/Inbox.md` fresh (overwrite it; it holds only the latest digest) with a `# Inbox <date>` heading. Write it through the vault's real path (the target of the main checkout's `data/` symlink), since worktrees have no `data/`.

3. Work through the papers in number order, finishing each before you load the next:
   - Get this paper's entry only:
     `uv run earstuffing inbox | jq '.[] | select(.slug == "<slug>")'`
   - For a new episode, read its `summary.txt`.
   - If `discussion_edited` is true, `new_discussion` is the whole file, not new material: the file was edited, so the tool had nothing to diff against. Do not summarize it as new. Work out what is actually new by checking each reply against what the vault already records — the topics, projects and `[[To-do]]` items it links. A note id is a timestamp, so a reply under an old id is usually old; a later entry elsewhere can also supersede one, and then the digest reports the current position, not the superseded one. If nothing is new, give the paper one line saying so and why, and move on.
   - Read whatever else you need to summarize the new discussion faithfully, from this paper only: `meta.json`, `notes.md`, `discussion.md`. Use the Read tool, not shell commands. Don't read the PDF at this stage.
   - Append this paper's section to `data/Inbox.md` straight away:
     - `## [[Paper N]]: <title>`
     - For a new episode, one sentence on the paper.
     - For new discussion, each note answered: a one-line summary of what the note said or asked (not its first sentence, which is often a preamble), then the reply in two or three sentences, then `[[episodes/<slug>/discussion#Re note <id>|Reply]]`. Drop the colon from the heading: Obsidian heading links omit it.
     - Anything a reply left open or asked the user about.
     - If `unanswered_notes` is not empty, list those note ids under "Unanswered notes" with a one-line summary of each from `notes.md`. They were filed but never replied to; don't summarize them as replies.
   - In chat, print one line: `Paper N: <title> - done`.

   Since each section is written as it is finished, `Inbox.md` shows how far a run got if it stops partway.

4. Append a "Pages created or changed" section linking new or changed topics, projects and `[[To-do]]`, saying which are new. Open the note with `open "obsidian://open?vault=earstuffing&file=Inbox"`. In chat, give the digest in the same layout without links, newest-numbered paper last.

5. Run `uv run earstuffing inbox --mark` so these items are not shown again. Unanswered notes keep showing until `discussion.md` has a `## Re: note <id>` reply; offer to answer them following the voice-notes runbook in `CLAUDE.md`.

6. Then discuss as `/paper` does, one paper at a time: when the user picks a paper, read its PDF at the `pdf` path (Read in page ranges of at most 20 pages) or `page.md` for a website entry with no PDF, and `script.md`, then discuss as a colleague who has read it closely, answering from the paper, saying where it is silent, and pushing back where the user or a reply got something wrong. Load a paper's full text only when it comes up. When a point is settled, append it to that paper's `discussion.md` under `## <date>: <topic>`, linking topics as `CLAUDE.md` describes, and say what you recorded. Add a link to it under "Pages created or changed" in `data/Inbox.md`.
