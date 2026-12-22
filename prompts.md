# Prompt Log

Paraphrased, program-related prompts, newest first.

## User Prompt 24

- **Timestamp:** 2026-12-22T00:00:00-05:00
- **Goal:** Record XML/XMP output as a possible future option.
- **Summary:** Add a future task for updating existing XMP sidecars with accessibility alt text while preserving all other metadata, and evaluate CraftLibs versus ExifTool after confirming the XML schema.
- **Computer:** XPS-8950
- **Agent:** Codex

## User Prompt 23

- **Timestamp:** 2026-12-22T00:00:00-05:00
- **Goal:** Add source-code and repository links to the bottom of the local web page.
- **Summary:** Add a footer with a direct application source-code link and the repository root, and style and test both links.
- **Computer:** XPS-8950
- **Agent:** Codex

## User Prompt 22

- **Timestamp:** 2026-12-21T00:00:00-05:00
- **Goal:** Make each generated alt-text description independent.
- **Summary:** Update the standard model instructions so images in a multi-image request are described as standalone images, prohibit cross-image references, and document batch size 1 as the fallback when a model still compares images.
- **Computer:** XPS-8950
- **Agent:** Codex

## User Prompt 21

- **Timestamp:** 2026-12-19T18:53:54
- **Goal:** Finish the website's first release.
- **Summary:** Link to the website from the README, fix text on the home page that wraps too early, then commit to `main` and push.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 20

- **Timestamp:** 2026-12-19T18:34:35
- **Goal:** Warn about graphics card use, and describe the repository.
- **Summary:** Publish the website, then add a warning that the program can use most of the graphics card's memory and slow down other programs. Suggest a repository description.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 19

- **Timestamp:** 2026-12-19T17:48:35
- **Goal:** Build the website.
- **Summary:** Build a local preview of the website, using screenshots of the running tool. Add arrows that explain each control, and keep the originals suitable for a later Remotion video.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 18

- **Timestamp:** 2026-12-19T17:41:22
- **Goal:** Clean up and publish.
- **Summary:** The web page works. Remove anything no longer needed, including the private starting material, then merge into `main` and push. Use the supplied screenshot in the README and on the future website, which must not contain the private material.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 17

- **Timestamp:** 2026-12-19T17:19:53
- **Goal:** Remember the API key between sessions.
- **Summary:** Store a key typed into the web page in the browser, and reload it automatically.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 16

- **Timestamp:** 2026-12-19T17:15:07
- **Goal:** Fix the web page's appearance and defaults.
- **Summary:** Pre-fill the options and the standard instructions, put the output checkboxes beside their labels, and make the page follow the design standard. The page appeared unstyled.
- **Computer:** XPS-8950
- **Agent:** Claude Code
- **Technical context:** the symptoms matched opening `index.html` directly, without the tool running.

## User Prompt 15

- **Timestamp:** 2026-12-19T17:12:42
- **Goal:** Complete the installation instructions.
- **Summary:** In the README, explain how to download the tool as a ZIP file, with GitHub Desktop or from the command line, and consider adding help for installing Strata.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 14

- **Timestamp:** 2026-12-19T17:10:48
- **Goal:** Make the outputs optional.
- **Summary:** Give PicCraft files and the CSV file a checkbox each, provided the CSV is not needed to continue a job.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 13

- **Timestamp:** 2026-12-19T17:09:11
- **Goal:** Improve the web interface.
- **Summary:** Link every mention of PicCraft to its website, put the standard instructions into the text field when that button is clicked, and keep improving the appearance.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 12

- **Timestamp:** 2026-12-19T17:07:13
- **Goal:** Build the web interface.
- **Summary:** After asking about batch size, how the speed average is calculated and how much work a web interface would be, asked for the web interface to be built.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 11

- **Timestamp:** 2026-12-19T16:53:27
- **Goal:** Document how to run the program.
- **Summary:** Add the Python instructions for running the script to the README.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 10

- **Timestamp:** 2026-12-19T16:52:15
- **Goal:** Simplify how progress is tracked.
- **Summary:** Stop keeping thumbnails. Track processed photos in a file, or by another efficient method, so that jobs restart well, especially after photos have been added.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 9

- **Timestamp:** 2026-12-19T16:23:36
- **Goal:** Confirm how thumbnails are organized.
- **Summary:** Asked where the CSV file and thumbnails folders go, and whether photos with the same filename in a folder and its subfolder could clash now that thumbnails are no longer named by hash.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 8

- **Timestamp:** 2026-12-19T15:31:02
- **Goal:** Set the image size and run the real test.
- **Summary:** Keep 960 pixels as the default, then process the whole test folder.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 7

- **Timestamp:** 2026-12-19T15:31:02
- **Goal:** Understand processor use.
- **Summary:** Asked why Python was using so much processor time, and whether that work could move to the graphics card.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 6

- **Timestamp:** 2026-12-19T15:31:02
- **Goal:** Approve the command line, benchmark and real test.
- **Summary:** Go ahead, creating the thumbnails folder inside the test folder. Normal use will target a higher-level folder, such as one for a year.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 5

- **Timestamp:** 2026-12-19T14:49:06
- **Goal:** Show benchmarks in the program.
- **Summary:** Show average tokens per second in and out, and images per hour. In the web interface, add running time histories such as tokens per hour.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 4

- **Timestamp:** 2026-12-19T14:49:06
- **Goal:** Choose the GUI approach.
- **Summary:** Asked for the GUI plan, and suggested that a web-based interface may be better.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 3

- **Timestamp:** 2026-12-19T14:49:06
- **Goal:** Support very large collections over many sessions.
- **Summary:** Cataloguing may cover tens or hundreds of thousands of images, so the program must work out its current status when it starts new batches.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 2

- **Timestamp:** 2026-12-19T14:49:06
- **Goal:** Answer the planning questions.
- **Summary:** Use PicCraft's `DESIGN.md` for the website, name the project after the repository folder, and add CSV output. Consider naming the catalog folder for thumbnails. Use a supplied folder with subfolders for the first real test, and optimize batching and parallel work for the highest throughput.
- **Computer:** XPS-8950
- **Agent:** Claude Code

## User Prompt 1

- **Timestamp:** 2026-12-19T14:35:28
- **Goal:** Initialize the project and plan the local photo alt-text utility.
- **Summary:** Set up this repository with the Agentic Project Initializer, then follow the starting brief. The program is a standalone Windows desktop utility, intended for public release. The user points it at a folder; it finds every JPEG in the tree, keeps a thumbnail of each, gets a short alt-text description from a vision model running locally in Strata, and saves it in a PicCraft sidecar beside the photo while showing progress in a window. Source photos are never changed. Present a plan and the open questions, and wait for approval before implementing.
- **Computer:** XPS-8950
- **Agent:** Claude Code
- **Technical context:** Python, Tkinter and Pillow; one processing module shared by the GUI and a command line.
