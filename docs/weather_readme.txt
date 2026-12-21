Weather file must be a .csv or comma delimited .txt file where each row denotes:
Date(MM/DD/YYYY), Max Temp (C), Min Temp (C), Avg Temp (C), Windspeed (m/s), Rainfall (mm),
Hours of daylight (optional).

Every value except hours of daylight is required. Rows with blank, NaN, or infinite
values are rejected.

Weather rows must be in chronological order with exactly one row per calendar day.
Duplicate dates, out-of-order dates, and missing days are rejected.
Loading a valid file replaces any previously loaded weather. A rejected file
leaves the previous weather unchanged.

The weather must cover every day from SimStart to SimEnd, or the model will not run.
If either date is not set, the first or last day of the weather file is used.
