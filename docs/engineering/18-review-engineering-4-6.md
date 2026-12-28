# Review of Engineering 4.6

28 December 2026 · reviews [Engineering 4.6](14-engineering-4-6-report.md) · evidence: [`experiments/20_engineering_4_6_review`](../../experiments/20_engineering_4_6_review), `tests/test_service_robustness.py`, mutations M111–M117

**Who did this.** The development agent that also writes this code made this review. It is not an independent one. It targeted the parts a trial leans on that earlier reviews had not covered: the service boundary, the worker, explanations, trial preparation and approvals. The routing core was not reviewed again; its evidence is still the oracle, the 4.5 review and the earlier mutation runs.

**Result.** Eight findings, all reproduced on the code before it was changed. One could stop a trial session for good. All are fixed or bounded, each with a test. One preparation step still depends on TfL (S6).

| | Finding | Effect in a trial | Now |
|---|---|---|---|
| S1 | A list sent as a traveller's id ended the only worker thread | Every later request waited for ever; only a restart helped | Names are checked at the boundary, and no failure ends the worker |
| S2 | Wrong types (`travellers: 5`) escaped as Python errors | A crash instead of a refusal | Refused as `invalid_request` |
| S3 | The optional "if you miss it" explanation counted against the deadline | A finished plan could be thrown away as `expired` | Lateness is decided when the plan is ready. The explanation stops 0.5 s before the deadline |
| S4 | Answers were kept for the life of the process | Memory grew, and people's requests stayed in it | Kept 30 minutes, at most 200 |
| S5 | Close to the end of the timetable window, "you would arrive 12 minutes later" was stated as exact when later services were outside the data | A wrong fact late in the evening | Each fact has `exact`; the app says it cannot tell |
| S6 | The documented preparation steps dropped TfL's change times: the survey was fixed to 18 December, and evidence for another date is ignored | Trial plans on Unison's own defaults, which are too short at some large stations | `unison.cli prepare` surveys the trial date, and refuses to finish without the evidence |
| S7 | Bus files name each bank holiday separately, and ingestion only approximates those rules | Wrong bus times on those days | `prepare` refuses bank holidays (GOV.UK's list), 24–26 and 31 December |
| S8 | An approval's id did not cover the requirements | A yes to one proposal could be read as a yes to the same journeys with a promise dropped | The id covers them. (Changes stay off in the trial) |

## Found while fixing

* **TfL turned the survey away.** On 28 December TfL's journey planner answered all 191 survey requests with HTTP 403 and a browser check, for programs without a key. Its stop and line endpoints still answered. The survey had stored those refusals as answers, so every later run would have found no change times. It now stops at the first refusal, stores nothing, and sends `TFL_APP_KEY` when that is set. **Not verified:** that a key is enough. No key was available, and Unison does not work around the check.
* **A timetable without the survey is for practice only.** `prepare --without-tfl-changes` builds one. The web app then runs in practice mode and says so on every screen.
* **The explanation scans were slow.** Each scan read to the end of the timetable (about 0.7 s on London). They now stop at the arrival, and all 57 changes in four London test requests were explained in time.
* **Explanations now cover every category,** not only Balanced, because the app lets a group choose any of them.

## Not covered

* A person outside the project has not reviewed 4.6. For a wider or unsupervised release, that is still needed.
* The native kernel was checked on this Windows machine only. The service repeats its own check at each start and turns the kernel off on any difference.
* No London change times have been observed. The [field-trial plan](17-engineering-5-field-trial-plan.md) collects the first.
