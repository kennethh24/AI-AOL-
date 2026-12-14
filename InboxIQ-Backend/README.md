# InboxIQ backend

InboxIQ ranks English emails by urgency. This first version runs on one computer with Python 3.10+ and the standard library. It needs no API key or package installation.

## Try it on Windows

1. Extract the ZIP. Double-click `Start-InboxIQ.cmd` in the extracted folder.
2. Look for **Project report due tonight** in the console. It should show **High**. The 12 examples come from `sample.csv` and do not change your inbox.
3. Leave the console open and visit http://127.0.0.1:8000/health. A working server returns `"status": "ok"`.
4. Press Ctrl+C in the console to stop. To use a different port, run `py server.py --port 8001` in that folder and change the URL accordingly.

You can also run `py server.py --demo` for predictions only or `py server.py` for the server only. Replace `py` with `python` if needed.

## Send your first email to the classifier

With the server running, open PowerShell in the extracted folder and paste this block. It scores one fictional message without saving it.

```powershell
$api = 'http://127.0.0.1:8000'
$message = @{
    sender = 'Arif Rahman'
    subject = 'Project report due tonight'
    body = 'Please upload your final assignment before midnight tonight. Late submissions lose marks.'
} | ConvertTo-Json
Invoke-RestMethod "$api/predict" -Method Post -ContentType 'application/json' -Body $message
```

Expect `predicted` to be `High` with a score around 0.959. This is a model score, not a measured chance of being correct.

To save the email, change its priority manually and check the result, run the next block in the same window.

```powershell
$saved = Invoke-RestMethod "$api/emails" -Method Post -ContentType 'application/json' -Body $message
Invoke-RestMethod "$api/emails/$($saved.id)" -Method Patch -ContentType 'application/json' -Body '{"urgency":"Medium"}'
(Invoke-RestMethod "$api/emails").emails | Format-Table id, subject, predicted, urgency
```

To import the 12 sample emails, run this once. Repeating the command adds another copy.

```powershell
Invoke-RestMethod "$api/emails/import" -Method Post -ContentType 'text/csv' -InFile '.\sample.csv'
```

## API reference

| Method | Path | What it does |
| --- | --- | --- |
| GET | /health | Checks that the service is responding. |
| POST | /predict | Scores a JSON message without writing it to disk. |
| POST | /emails | Scores and saves one JSON message. Returns its ID and the saved fields. |
| POST | /emails/import | Accepts UTF-8 CSV as text/csv with sender, subject and body columns. Invalid rows reject the whole batch. |
| GET | /emails?limit=50&offset=0 | Lists up to 100 per request. Sorts High, unclassified, Medium, Low and newest ID first within each group. |
| GET | /emails/1 | Reads one saved record. |
| PATCH | /emails/1 | Sets urgency to High, Medium or Low. Use `{"urgency":null}` to restore the original prediction. |

JSON requests use application/json. Include a nonempty subject or body. Sender is optional. The limits are 320 characters for sender, 500 for subject, 50,000 for body, 500 emails per import and 2 MiB per request. Saved dates use UTC.

## How a prediction works

1. `server.py` reads a request and passes it to `inbox.py`.
2. The classifier joins the subject and body. It counts known words and adjacent pairs and applies TF-IDF weights so common terms have less influence.
3. Logistic regression uses the weights in `model.json` to assign three scores. The highest one determines `predicted`. A top score below 0.60 triggers `needs_review`. This is a provisional cutoff. If nothing matches the vocabulary, the prediction is null and review is required.
4. SQLite stores the original prediction and any manual correction separately. Display `urgency` for the effective priority. A correction clears the review flag and does not retrain the model.

## Check the implementation

Run these commands in PowerShell from the extracted folder.

```powershell
py -m unittest -v
py train.py
```

The default tests use in-memory HTTP messages and a temporary SQLite file. For a live local connection test, run `$env:INBOXIQ_LIVE_TEST = '1'` before the test command. The tests use temporary ports and do not touch your inbox.

Running `train.py` rebuilds the model from 150 fictional English examples in `training.txt` and writes holdout predictions to `predictions.csv`. Restart the server after retraining. The included model got 44 of 45 examples in `holdout.txt` and 15 of 18 harder cases in `challenge.csv` correct. Both sets are synthetic. Canceled deadlines, optional events and indirect requests can be misleading. Review important results manually.

## Local use

The service listens only on 127.0.0.1. It has no login or encryption at rest. Use fictional messages while testing. Saved messages are in `inbox.sqlite3` next to the code. Keep that file private. The backend has no Gmail connection and sends no mail.
