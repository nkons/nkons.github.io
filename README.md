# nkons.github.io

Personal homepage of Nikos Konstantinou, served by GitHub Pages from the `master` branch. GitHub builds it with Jekyll on every push to `master`.

- `index.html`: the homepage content
- `_layouts/default.html`: the page shell and the menu at the top
- `_layouts/post.html`: how a post looks
- `stylesheets/styles.css`: styles

## Write a post

1. Create a file in `_posts/` named with the date and a short name, e.g. `_posts/2027-01-15-my-first-post.md`.
2. Start it with:

   ```
   ---
   title: My first post
   ---
   ```

3. Write the post in Markdown below that (see `_drafts/example-post.md`).

When the post is shared (e.g. on LinkedIn), the preview shows its first paragraph. To use a different summary, add `description: One sentence about the post.` under the title.

The post appears at `/posts/my-first-post/` and in a "posts" section on the homepage, with a "posts" link in the menu. Readers can subscribe at `/feed.xml`.

Files in `_drafts/` (no date in the name) are never published.

## Preview locally

Needs Docker. Run `./preview.sh` and open <http://localhost:4000>. The first run takes a few minutes. Run `./preview.sh --drafts` to include drafts.

## Test

Run `./test.sh` before pushing a change to the page's scripts or menu. It tests the menu's scrolling and underline, the contact window and the contact form in a headless Chrome, and prints what passed and failed. Needs Docker, Python 3 and an internet connection; nothing is sent through the contact form. The tests are in `test/`.
