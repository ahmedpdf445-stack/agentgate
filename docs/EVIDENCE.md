# External evidence: what other people are reporting

This file exists so the problem statement does not rest on the author's opinion.
Everything here is somebody else's report, collected on 19 December 2026 from
public threads. Nothing in this file was measured by this repository, and none of
the numbers below are verified here: they are what the threads say.

Read this next to `results/before_after.md`, which is the part this repository
does measure. The two are deliberately kept apart.

## The pattern: output that looks right and is not

- r/devops, "Juniors are not learning anything anymore", 1454 points, December 2026:
  https://www.reddit.com/r/devops/comments/1ykkkrp/juniors_are_not_learning_anything_anymore/
- r/ExperiencedDevs, "NextGen SWE is depressing", 1431 points, 460 comments:
  https://www.reddit.com/r/ExperiencedDevs/comments/1ym18r1/nextgen_swe_is_depressing/
- Hacker News, discussion of an agent tool whose output needed checking line by line:
  https://news.ycombinator.com/item?id=50957204
- LinkedIn, Addy Osmani on reviewing machine-written code:
  https://www.linkedin.com/posts/addyosmani_ai-programming-softwareengineering-activity-7537417544517763072-CxHW

## The pattern: agents that work in the demo and fail in production

- LinkedIn, Nitor Infotech on context engineering for agents:
  https://www.linkedin.com/posts/nitorinfotech_contextengineering-aiagents-agenticai-activity-7538172788080242688-z8vQ
- r/ChatGPTPro on the newest model update and silent behaviour changes:
  https://www.reddit.com/r/ChatGPTPro/comments/1ymgjgf/it_is_evident_the_new_update_is_meant_to_weed_the/
- GitHub, anthropics/claude-code issue thread on usage limits and silent truncation:
  https://github.com/anthropics/claude-code/issues/116550

## The pattern: supply chain and self-hosted components breaking quietly

- Hacker News, Keycloak CVE discussion:
  https://news.ycombinator.com/item?id=50936177
- r/selfhosted, "Keycloak is pwned, 9.6 CVE":
  https://www.reddit.com/r/selfhosted/comments/1ynidyg/keycloak_is_pwned_96_cve/

## What is not here

X was not read. Its search requires a signed-in session that was not available
during collection, so nothing from X appears in this file or in the taxonomy.

No thread above was read in full. They are cited as evidence that people are
describing these failures in public, not as sources for any number in this
repository.

## How this repository relates to those reports

The reports say: output that looks correct is not correct, and the people
receiving it are the ones who find out. That is a claim about the world.

This repository says something narrower and checkable: on 24 cases, two
pipelines of ordinary construction produced 30 plausible-but-wrong values, and a
gate that checks provenance, arithmetic, completeness and safety routing stopped
25 of them, at the cost of 15 refusals and no false refusals. Both statements are
in `results/before_after.md`, reproducible with `./scripts/reproduce.sh`.
