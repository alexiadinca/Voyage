# Destination picks: test guide (`VOY-146`)

How to test the destination picks (VOY-142) on the **deployed app**, from the last question of the questionnaire to the dashboard, including every case where the app must say no.

The picks are required for every user, so a bug here can lock people out of the app. Run every item below, record the result, and only then close VOY-146.

---

## Before you start

- **Use test accounts only.** Every saved pick adds rows to `ml_destination_examples`, which is training data. Delete the accounts afterwards (see [Clean up](#clean-up)).
- Check that the migration `20261207120000_add_user_profiles_destination_picks_completed_at.sql` is applied to the hosted database (Supabase → **Database → Migrations**). Without it, `GET /profile` fails for everyone.
- You need three accounts:
  - **A**: a new account, created during the test.
  - **B**: an account that finished the questionnaire **before** this change and has a top 5 from the old "Rate destinations" page. If you don't have one, create it before deploying this change, or ask in the team chat.
  - **C**: a new account, used for the "close the browser in step 2" case.

---

## 1. The main path (account A)

| # | Step | Expected |
|---|------|----------|
| 1.1 | Register a new account and confirm the email. | You land on the questionnaire. |
| 1.2 | Answer all 30 questions and press **Save preferences**. | You go straight to step 1 of the picks. The dashboard is never shown. |
| 1.3 | Pick 5 favourites in order. Reorder them with the arrows, then **Continue**. | The tray shows 1–5 in your order. |
| 1.4 | Pick 5 more and press **Continue**. | Your top 5 are faded, with a "Top 1" … "Top 5" badge. |
| 1.5 | Pick the 5 least appealing and press **Finish**. | The summary shows the three lists, with the top 5 in order. |
| 1.6 | Press **Continue to place tags**. Pick tags or press **Skip for now**, then **Continue to dashboard**. | The tag offer is shown above the profile summary, then the dashboard opens. |
| 1.7 | Sign out and sign back in. | The dashboard opens directly, with no picks. |
| 1.8 | Profile tab → **Rate destinations**. | The same three steps open, filled with your picks. **Back** on step 1 returns to your account. |

Then **repeat 1.1–1.8 once on a phone**, or in a 375-pixel-wide window (Chrome DevTools → Ctrl+Shift+M → width 375). Check that:

- the cards are in two columns,
- no destination name breaks in the middle of a word,
- the page does not scroll sideways,
- the bar with **Back** and **Continue** stays at the bottom of the screen.

## 2. Cases that must be refused or handled

| # | Do | Expected |
|---|----|----------|
| 2.1 | In any step, tap a 6th destination. | It is not picked, and the bar says "Remove one of your five to pick a different one." |
| 2.2 | In step 2 or 3, tap a destination picked in an earlier step. | Nothing happens. The card is faded, with a badge saying where it is used. |
| 2.3 | With fewer than 5 picked, try **Continue**. | The button is disabled, and the bar says how many are missing. |
| 2.4 | Account C: finish the questionnaire, do step 1, and close the browser in the middle of step 2. Sign in again. | You are back on the picks, not on the dashboard. |
| 2.5 | Account B: sign in. | You are sent to the picks **once**, with the old top 5 already filled in. After **Finish**, signing in again opens the dashboard. |
| 2.6 | Send the save request by hand with 4 ids in a list, with a duplicate id, and with an unknown id. See [Sending requests by hand](#sending-requests-by-hand). | Each one is refused with **422**, and nothing is stored (check with [query A](#a-stored-answers)). |
| 2.7 | Turn the network off (DevTools → **Network** → **Offline**) on step 3 and press **Finish**. | An error says "We could not reach Voyage", and the picks stay on screen. Turn the network back on and press **Try again**: the summary opens. |

## 3. Check the stored data (account A)

Run these in Supabase → **SQL Editor**. Replace `TEST_EMAIL` with the account's email.

### A. Stored answers

```sql
select d.slug, r.answer, r.top_rank
from destination_ratings r
join destinations d on d.id = r.destination_id
where r.user_id = (select id from auth.users where email = 'TEST_EMAIL')
order by r.top_rank nulls last, r.answer desc, d.slug;
```

Expected: **15 rows**. 10 are `want_to_go`, of which 5 have `top_rank` 1 to 5 in the picked order, and 5 are `not_for_me`.

### B. Training examples

```sql
select destination_slug, answer, top_rank, label, sample_weight, label_version, created_at
from ml_destination_examples
where user_id = (select id from auth.users where email = 'TEST_EMAIL')
order by id;
```

Expected after the first save:

| Group | Rows | `label` | `sample_weight` |
|-------|------|---------|-----------------|
| Top 5, in order | 5 | 100, 96, 92, 88, 84 | 1.0 |
| Also like | 5 | 65 | 0.5 |
| Least appealing | 5 | 15 | 0.5 |

`label_version` is 1 on every row.

### C. A change adds rows only for what changed

1. Note the number of rows from query B.
2. Profile tab → **Rate destinations**. Replace **one** favourite with a destination that was not picked, then press **Finish**.
3. Run query B again. Expected: exactly **2** new rows. One is for the new favourite, with the rank of the one it replaced. The other is for the replaced destination, as `no_opinion` with an empty label.
4. Press **Finish** again without changing anything. Expected: **no** new rows.

### D. The done flag

```sql
select destination_picks_completed_at
from user_profiles
where user_id = (select id from auth.users where email = 'TEST_EMAIL');
```

Expected: a time after the first **Finish**, unchanged by later saves.

---

## Sending requests by hand

1. Sign in on the deployed app with a test account that finished the questionnaire.
2. **Get the token:** DevTools (F12) → **Network** → reload the page → click any request to `/api/v1/...` → **Headers** → copy the `Authorization` value without the word `Bearer`.
3. Open the deployed backend's `/docs` page → **Authorize** → paste the token.
4. Get 15 real ids from the SQL Editor:

   ```sql
   select json_build_object(
     'top',   (select json_agg(id) from (select id from destinations where active order by slug limit 5) t),
     'liked', (select json_agg(id) from (select id from destinations where active order by slug offset 5 limit 5) t),
     'least', (select json_agg(id) from (select id from destinations where active order by slug offset 10 limit 5) t)
   );
   ```

5. In `/docs`, open **PUT /api/v1/profile/destination-picks** → **Try it out**. Send each of these, changed from the body above:

   | Body change | Expected |
   |-------------|----------|
   | Remove one id from `top` (4 left) | 422, "List should have at least 5 items after validation, not 4" |
   | Put the first `top` id in `least` too, in place of one of its ids | 422, "Each destination can appear only once across the three lists." |
   | Replace one id with `00000000-0000-4000-8000-000000000000` | 422, `details` names the field, for example `least.4` |

6. After the three requests, query A should still show what was there before.

---

## Recording the results

Add a comment on **VOY-146** with:

- the date, the build or commit tested, and the browser and phone used,
- each item number (1.1–1.8, 2.1–2.7, 3A–3D) marked **passed** or **failed**,
- the test account email used for each part.

For every failure, create a **bug** ticket with the steps to reproduce it, and link it to VOY-146.

## Clean up

Delete every test account from the admin panel (**Admin → Users**), so their picks do not end up in the training data. Then check that query B returns no rows for those emails.
