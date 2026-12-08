# BookForge

Windows desktop app that automates making books to sell on **Amazon KDP**, **Etsy** and **Gumroad**:
coloring books, puzzle books, journals/planners/logbooks and full-length novels.

Every book comes out ready to upload:

| Folder | What's inside |
|---|---|
| `KDP/interior.pdf` | Paperback interior. Fonts are embedded, mirrored margins and the gutter follow KDP's page-count table, no bleed |
| `KDP/cover.pdf` | Full-wrap cover (back, spine, front) with 0.125 in bleed. The spine width is worked out from the page count and paper type, and a space is left clear for the barcode |
| `KDP/kindle.epub` + `kindle_cover.jpg` | Kindle ebook (novels) |
| `Etsy/*.pdf` | Printable downloads in US Letter and A4 |
| `Etsy/listing_*.jpg` | Gallery images for the listing (cover mockup, page collage, close-up) |
| `listing.txt` | KDP title, subtitle, description, 7 keywords and categories, plus the Etsy title, 13 tags and description |

## Book types

- **Coloring books**: original procedural line art in these styles: mandalas, stained glass, rose windows, zen patchwork, floral doodles, geometric tiles, big shapes for kids, friendly pictures for kids, mixed, and quote pages with outlined lettering. A slider sets the detail from kids to adults. You can also import a folder of your own line-art images. Pages are single-sided, and the book includes a color test page and a "belongs to" page.
  - Mandalas draw from 20 ring motifs and 6 center types, with any symmetry from 6 to 32. Pages are laid out in 6 ways: single, cluster, cropped close-up, 2x2 grid, decorative frame, and corner fills.
  - Each book has its own **style DNA**: a set of motifs, symmetries, layouts and proportions. Every page in a book is unique but shares the book's family look. Use "New look" to pick a different DNA.
- **Puzzle books**: word search, sudoku (each with exactly one solution), mazes, word scrambles and crosswords, with answer keys at the back. Tick one type for a single-type book (for example all mazes) or several to mix them.
  - **Experience levels**: Beginner (ages 3-5), Easy (6-8), Medium, Hard and Expert. The level sets maze size and line thickness, word-search grid size and directions, sudoku clue count, crossword size and scramble word length.
  - **Mazes**: rectangle, round (circular rings, finish in the centre), circle, heart, star, hexagon, diamond, triangle or mixed shapes. They can have themes (garden, space, ocean, pets, treats, holiday, road trip, pirates) with start and goal pictures and decorations to color in. Every maze is a "perfect" maze: one connected route from start to finish, which the generator checks.
  - **Crosswords**: free-form crisscross grids. Every word crosses another, and the generator checks that every row and column of letters is a clued word. Clues come from AI, from your own `word: clue` lines, or from the built-in clue lists.
- **Series**: in the Library, "Make next in series" creates more books from an existing one. They reuse its settings and a slightly changed style DNA, and you can choose how similar they are and whether to keep the cover colors. Novels continue with the same characters and world in a new story.
- **Kids activity books**: dot-to-dot pictures, tracing letters A-Z (each with a word and a picture to color) and numbers 0-10, spot the difference, counting pages, themed mazes and simple coloring pages, with answers at the back. The experience level sets dot counts, the number of differences, how high the counting goes, and maze size.
- **Journals / planners / logbooks**: lined (wide or college ruled), dot grid, graph paper, blank, draw-and-write, gratitude, daily planner, weekly planner, habit tracker, reading log, recipe book, workout log and budget.
- **Novels**: written chapter by chapter by a local [Ollama](https://ollama.com) model. The app first makes a story bible and an outline, keeps continuity notes as it goes, and writes the back-cover blurb. Progress is saved after every chapter, so you can stop and resume. The paperback is typeset with chapters starting on right-hand pages, running heads and hyphenation.

## Customization
For each book you can set:

- Trim size and paper type
- Cover colors, title font and badge, back-cover text, and a pen name for that book
- Which printable sizes to make
- Series: make N volumes at once, each with new designs

Per type you can also set:

- **Coloring**: mandala symmetry, line thickness, a frame around each design, page numbers, and the front and back pages
- **Puzzles**: grid size, words per puzzle, maze size, sudoku per page (1, 2 or 4), solutions on or off, types mixed or grouped, and your own word lists (`Theme: word, word, ...`)
- **Novels**: genre, premise, audience, tone, point of view, tense, length, chapter count, dedication and chapter labels

## Pre-flight checker
After every book (and from the Library's **Pre-flight check** button) BookForge inspects the files and writes `preflight.txt`. The Library marks each book ✅, ⚠️ or ❌.
- **Interior**: page count is within KDP's limits for the trim size and paper, every page is the exact trim size, all fonts are embedded, and no ink sits within 0.25 in of the edge or inside the gutter.
- **Cover**: the size matches the spine width for the page count, fonts are embedded, the barcode area is clear, and there's no spine text under 80 pages.
- **Kindle**: the EPUB structure is valid and the cover size is right.
- **Listing**: title plus subtitle within 200 characters, no banned phrases, common trademarks, 4,000-character description limit, 7 keywords, and Etsy's 140-character title and 13 tags of 20 characters.
- **Etsy files**: no more than 5, each up to 20 MB, file names up to 70 characters.
- **Duplicates**: warns about repeated titles and near-identical pages across your books.

## Publishing (🚀 Publish tab)
- **Schedule**: KDP currently allows about 3 new titles per day, so **Plan schedule** spreads your ready books across days without going over the limit. A novel counts as 2 titles (paperback plus Kindle eBook). Books due today are highlighted, and each book's status is tracked: scheduled → uploaded → live.
- **KDP upload helper**: lists every field of KDP's form for the selected book, top to bottom, with copy buttons for the title, subtitle, series, description and each of the 7 keywords. It also shows the trim size, paper, bleed and cover finish to pick, the exact files to upload, and the answers for KDP's AI-content question (BookForge records what AI wrote for each book). BookForge doesn't log into KDP for you; you click submit yourself.
- **One-click Etsy drafts**: connect your Etsy shop once (Settings → Etsy), and **Create Etsy draft** makes a digital-download listing with the title, tags, description, listing photos and printable PDFs. It stays a draft so you review it and publish it yourself.

### Etsy one-time setup
1. In the BForge repo on GitHub, go to Settings → Pages → *Deploy from a branch* → `main` / `/docs`, and save. This publishes the sign-in page `https://kefirman9000.github.io/BForge/etsy-callback.html`.
2. Create an app at <https://www.etsy.com/developers/your-apps> and add the URL above as its callback URL.
3. Paste the app's keystring and shared secret in BookForge Settings → Etsy, save, press **Connect Etsy**, approve, and paste the code back into BookForge.
4. Pick an Etsy category for each kind of book with **Find…**.

## AI (optional except for novels)
Install Ollama and pull a model, e.g. `ollama pull qwen2.5:14b` (or `llama3.1:8b` on smaller GPUs).
BookForge uses it for novels, quotes, themed word lists, listing copy and the **"Fill queue with ideas"** button.
Without Ollama, everything except novels still works, using built-in text.

## Queue
Add books with **Add to queue**, or press **Make now**. The queue runs one book after another in the background and survives restarts. Novels continue from the last finished chapter.

## Run from source
```
run_from_source.bat
```
Windows builds are published to Releases automatically when `__version__` in `bookforge/__init__.py` is bumped
and pushed to `main`; the in-app **Check for Updates** button installs them.

## Before you publish
Check every file in KDP's previewer. When KDP asks, declare AI-generated content honestly. Also check that your titles and keywords don't use trademarks.
