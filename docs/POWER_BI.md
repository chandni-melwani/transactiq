# Power BI report

A one-page report on trends, for a manager. Analysts keep using the main app.

**Not tested in Power BI yet.** The database side is built and tested. The clicks below follow
Microsoft's [PostgreSQL guide](https://learn.microsoft.com/en-us/power-query/connectors/postgresql)
and have not been tried, because Power BI Desktop is not installed on this computer.

## 1. Prepare the database

Power BI gets its own login. It can read two summary tables and nothing else. They hold no
account numbers, phones, payment IDs or notes, because report files are easily passed around.

Add a line to `.env` with a password you make up. It must differ from the other one:

```
REPORT_PASSWORD=choose-something
```

With the database running and loaded, add pretend decisions if there are none, then prepare it:

```powershell
python -m transactiq.demo
```

```powershell
python -m transactiq.reporting
```

## 2. Connect

1. Install [Power BI Desktop](https://aka.ms/pbidesktopstore) from the Microsoft Store. It is free.
2. Choose **Get data**, then **PostgreSQL database**.
3. Server: `localhost:5433`. Database: `transactiq`. Mode: **Import**.
4. Choose **Database** sign-in. User: `transactiq_report`. Password: the one from step 1.
5. If it warns that the connection is not encrypted, choose **OK**. The data stays on this computer.
6. Tick `reporting.days` and `reporting.decided_payments`, then **Load**.
7. Rename the tables to `Days` and `Decided`.
8. In the model view, drag `Days[day]` onto `Decided[day]`. It should say one-to-many.

| Table | One row for each | Columns |
|---|---|---|
| `Days` | day | payments, left_unchecked, fraud, safe, not_sure |
| `Decided` | payment the analyst decided on | day, hour, amount, paid_to, decision, risk_when_decided |

## 3. Add the calculations

Choose **New measure** for each of these:

```
Fraud found = CALCULATE(COUNTROWS(Decided), Decided[decision] = "Fraud") + 0
```

```
Money in that fraud = CALCULATE(SUM(Decided[amount]), Decided[decision] = "Fraud") + 0
```

```
Share that was fraud = DIVIDE([Fraud found], CALCULATE(COUNTROWS(Decided), Decided[decision] IN {"Fraud", "Safe"}))
```

## 4. Build the page

Choose **View > Themes > Browse for themes** and pick [power_bi_theme.json](power_bi_theme.json).

| Visual | Fields | What it answers |
|---|---|---|
| Three cards | the three calculations | How are we doing? |
| Column chart | Days[day], Fraud found | Is fraud rising? |
| Bar chart | Decided[risk_when_decided], Share that was fraud | Can the risk number be trusted? |
| Bar chart | Decided[paid_to], Money in that fraud | Where does the money go? |
| Slicer | Days[day] | Choose a period |

Add a text box: "UPI-style simulated data, with pretend decisions. Not real UPI data." Call the
amount "money in that fraud", never "money saved": TransactIQ does not block payments.

## Limits

- Import mode copies the data. Press **Refresh** to see newer decisions.
- The demo decisions come from the simulator's answers, so they say nothing about the model.
- Anyone with the report file can read the data in it.
