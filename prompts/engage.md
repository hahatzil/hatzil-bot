# Engagement run (comments)

Read `state/engage.json` on main. It has:
- `comments`: comments on our posts. Those with `"status": "new"` still need an answer.
- `hot_posts`: the newest posts of the big pages in `posts/engage/pages.json`, with link, caption, likes and comments (empty if `hot_error` says the token can't read other pages).

## A. Answers to comments on our posts
For every `new` comment write one answer, in the voice of החציל: a dry news outlet that takes itself seriously.
- One or two short sentences. No emoji, no exclamation marks, never explain the joke.
- Play along with the commenter, never mock them. Thank them as if they were a reader sending a tip ("הפרטים הועברו לכתב שלנו בשטח").
- Skip (don't answer) spam, hate, or anything about tragedy, hostages or bereavement.
- Write `posts/engage/replies/YYYY-MM-DD-HHMM.json`:
  `{"replies": [{"comment_id": "<id>", "reply": "<text>"}]}`

## B. Evening list (only in the evening run)
Pick 5 posts that are hot (most likes/comments, last 24h) and safe: never tragedy, hostages, bereavement, victims.
If `hot_posts` is empty, find 5 of today's biggest Israeli stories and point to the Instagram page that posted them.
For each write one comment for Yair to paste by hand:
- Opens with "עדכון מהשטח:" or similar, then one absurd, very specific fake detail that pushes the story one step too far (numbers, places, brands).
- Under 25 words. No emoji. Mock situations and institutions, never the page or its users. No invented quotes in real people's mouths.
- Write `posts/engage/digest/YYYY-MM-DD.json`:
  `{"items": [{"page": "n12news", "url": "<post link>", "about": "<3-6 words>", "comment": "<text>"}]}`

Push the files to main. The bot sends them to Telegram; nothing is posted on other pages automatically.
