# Latest news

The homepage's Latest news carousel shows the **3 newest** files in this folder.

One file per item, named `YYYY-MM-DD-short-name.md` (the date is the one shown). Inside:

```
# The title

One paragraph of text. Links work like [this](/contact/?topic=idea).
```

Then run `python3 web/make_pages.py` and commit, or just commit: a GitHub Action does it for you
when a file here changes on `main`, and the site picks it up at the next deploy (within 15 minutes).
Older files can stay; only the newest 3 are shown.
