# Meeting walkthrough | Share one Mosaic model across two Tableau migrations

Use two different workbooks. **Intake Status Audit** is for rehearsal. **Agency Intake and Backlog** is for the meeting. Both use the existing published Mosaic model and the same warehouse. They ask different questions and use different panel arrangements.

| | Rehearsal | Meeting |
|---|---|---|
| Run to open | `rehearsal-status-audit` | `meeting-agency-backlog` |
| Source grouping | Status | Agency |
| Native visuals | Grid, vertical bar, pie | Pie, horizontal bar, grid, vertical bar |
| Model change in the recorded run | Add Logged Complaints. Bind Unique Requests and Repeat Request Records. | Add Distinct Complaint Types and Pending Record Share. Bind Requests and Repeat Request Records. |
| One point to make | Closed has 90 logged complaints and 88 distinct non-null request IDs. Unspecified has two repeats. | The pie uses Requests. The diversity bar uses a distinct count of complaint types. Pending share divides by all records at that agency. DOT is about 41.38% pending. The audit bar exposes two repeated NYPD records. |

Counts, rates and keys are checked on the reopened Strategy visuals. The model is also checked independently at Agency and Status grain. The report that feeds each dashboard references the same preexisting Mosaic model ID. Visual qualification covers the chart types, left-to-right order, and relative panel widths. Palette, labels, mark sizing and formatting differ between platforms.

## Proof on this workstation

Both named runs were launched from the TUI and reached **Configured stages passed**. The execution stages took about **2 min 24 sec** for rehearsal and **2 min 18 sec** for the meeting case. A fresh rehearsal fork took about **2 min 4 sec** of execution and published a separate matching dashboard. Its model stage recorded three read operations for the three existing metric IDs. These are measured times for this session, so the short meeting sequence uses completed evidence.

The rehearsal matched every value in all three Status groups. The meeting matched the count measures exactly across all nine agencies. Its largest difference from Tableau's exported pending share was 0.0000069. Both runs passed the geometry check and were published to the current user's Library.

## Set up your screens

1. Open a terminal from the repository root and run `./migrate`. Use roughly 120 columns by 34 rows so the details pane fits. From **Overview**, press **Tab** twice to reach **Migration runs**.
2. To select a run, press **/**, type its full name, and press **Enter**. If the prompt already contains a search, press **Ctrl+U** before typing. Use **↑/↓** to highlight the exact row. The two meeting runs should show **Passed** in the **State** column.
3. Pre-open the [Migration Factory infographic](<Migration Factory - Tableau to Strategy.png>), the [meeting Tableau screenshot](../../outputs/meeting/meeting_backlog/source_dashboard.png), and the [saved Strategy screenshot](../../outputs/runs/meeting-agency-backlog/dashboard/dashboard.png) in separate tabs or windows. To prepare the live Strategy view, select `meeting-agency-backlog` in the TUI, press **D**, then **/**, type `library_url`, and press **Enter**. Copy the URL into a browser tab using your Strategy sign-in. Confirm it opens the four-panel dashboard before screen sharing.

**Evidence viewer.** With a run highlighted, press **E**, use **↑/↓** to choose an item, then press **Enter**. In the document, press **/**, type a search term, and press **Enter** to jump to its first match. Use **Ctrl+U** to replace the previous query, **n** for the next match, and **↑/↓** to show neighboring JSON lines. Press **Esc** to return to the same run row. Repeat **E** for the next artifact.

## Rehearse before the meeting

1. In **Migration runs**, search for `rehearsal-status-audit` and highlight the **Passed** row. Open the [rehearsal Tableau screenshot](../../outputs/meeting/rehearsal_status/source_dashboard.png) to identify the grid, vertical bar, and pie. Return to the terminal.
2. Press **E**, select **Source IR**, and search for `Logged Complaints`. Point to `COUNT([complaint_type])` in the field's `formula`. Press **Esc**, then **E**, select **Mosaic model plan**, and search for the same name. Scroll down to `action` with value `add`. Search for `Unique Requests` and scroll to `bind` and its existing metric ID.
3. Press **Esc**, then **E**, and select **Visual plan and Playwright instructions**. Search for `"visualization": "pie"`. Use **↑** to show `metric_name` and **↓** to show `source_zone`. Press **Esc**, then **E**, and select **Reconciliation and layout checks**. Search for `"tableau": {` and show three source rows, three target rows, and zero mismatches. Open the [rehearsal Strategy screenshot](../../outputs/runs/rehearsal-status-audit/dashboard/dashboard.png) and point to Closed in the bar and pie charts. To show the exact values, open the [logged complaints export](../../outputs/runs/rehearsal-status-audit/dashboard/validation/1_strategy.csv) and the [unique requests export](../../outputs/runs/rehearsal-status-audit/dashboard/validation/2_strategy.csv) and point to the Closed row in each. It shows 90 complaints and 88 unique requests.
4. To practice the live controls, return to the rehearsal row and follow [Run a fresh copy from the TUI](#run-a-fresh-copy-from-the-tui) with the name `rehearsal-status-audit-practice`.

## Seven-minute meeting sequence

### 0:00–0:45 · Introduce the source

Show the infographic briefly, then switch to the Tableau screenshot. Point left to right at the Requests pie, complaint-type bar, pending-share grid, and repeat-record bar. Switch back to the TUI and highlight the passed `meeting-agency-backlog` row.

> “This workbook has four native panels. I’ll trace the pending-share grid and show how the dashboard uses an existing model.”

### 0:45–2:00 · Show the source IR

Press **E**, select **Source IR**, and search for `Pending Record Share`. Point to `AVG(IF [status] = 'Pending' THEN 1 ELSE 0 END)` on the `formula` line. Search again for `wedge-size`, then press **↑** a few times to show both encodings next to each other. The pie uses Agency for `color` and Requests for `wedge-size`. Press **Esc**.

> “The extractor keeps the formula and what each worksheet encodes. The pending-share denominator counts service records, including records with a null request ID.”

### 2:00–3:30 · Show what changes in Mosaic

1. Press **E**, select **Mosaic model plan**, and search for `Pending Record Share`. Show the translated formula and scroll to `"action": "add"`. The `id` is null in this plan because Strategy assigns it when the metric is created.
2. In the same viewer, search for `Repeat Request Records` and scroll to `"action": "bind"` and its existing ID. Press **Esc**, press **E**, and select **Mosaic deployment and metric IDs**. Search for `Pending Record Share` and scroll to the ID returned by Strategy. Press **Esc**.

> “This run adds new metrics to the existing Mosaic model and binds the repeat-record metric by its saved ID.”

### 3:30–4:45 · Show how the native visual is built

Press **E**, select **Visual plan and Playwright instructions**, and search for `"visualization": "pie"`. Show the nearby `metric_name` of `Requests`, the `group_name` of `src_agency`, and the `source_zone`. Search again for `configure_from_grid` to show the `Pie Chart` gallery choice and `retain_metric`. Press **Esc**.

> “The plan gives Playwright the chart type, measure, grouping, and source rectangle. The saved recipe builds and reopens the native dashboard.”

### 4:45–6:00 · Verify the output

Press **E**, select **Reconciliation and layout checks**, and search for `"tableau": {`. Show that the count measures have nine compared rows and zero mismatches. In the Pending Record Share entry, point to `maximum_absolute_difference` of `0.0000068966` against a tolerance of `0.0005`. Search for `maximum_normalized_difference` to show the geometry result of `0.0057`, about 0.57 percentage points of panel width or position. Switch to the prepared Strategy tab or the saved screenshot.

> “We query the saved Strategy visuals and compare them to Tableau. The values, panel order, and relative widths passed. The side-by-side views show the styling differences.”

### 6:00–7:00 · Close on two results

On the Strategy view, point to the DOT row in the pending-share grid and the NYPD column in the repeat-record chart. Read them as **41.38% pending** and **two repeat records**. If asked what goes to review, open the [modeling review draft](MODELING_REVIEW_DRAFT.md) and show the conditions that require engineering or a metric owner.

For a **five-minute slot**, use the formula in the source IR, the `add` and `bind` actions, the pie binding, and the Tableau comparison. Finish on the prepared Strategy view.

## Trigger a clean rebuild from the TUI

Use this at the start of a **ten-minute slot** to show a migration that creates both a Mosaic model and a native Strategy visual. The retired `stress-alternate-count-field` run is a separate, one-chart workbook with its own model. Its Requests metric uses `COUNT([complaint_type])`, grouped by Agency. Its original dashboard, backing report, and dedicated model were removed from Strategy. The rehearsal and four-panel meeting dashboards still use their shared model.

1. From **Overview**, press **Tab** twice for **Migration runs**. Press **/**, type `stress-alternate-count-field`, and press **Enter**. Point to the **Retired · Passed** row. **Passed** refers to the recorded checks. The old Library link belongs to the retired dashboard.
2. Press **/**, use **Ctrl+U** to clear the search, type `meeting-cold-start`, and press **Enter**. Highlight the exact **Ready** row. If you need to recreate the prepared plan, select `stress-alternate-count-field`, press **Enter** to open **Run stages**, press **K**, and enter a unique name. Wait for **Operation completed**, press **Esc**, and filter for that name. The fork copies the source and validation references into a fresh run.
3. With the **Ready** row highlighted, press **G**. At **Execute pending stages**, press **Enter**. Press **F3** to show the operation output, then **Esc**. Continue with the four-panel meeting sequence while the rebuild runs.
4. Return to the new run after the operation completes. When it shows **Passed**, press **E** and open **Mosaic deployment and metric IDs**. Search for `model_id` to show the ID assigned to the new model. Press **Esc**, press **E** again, and open **Reconciliation and layout checks**. Search for `mismatch_count` to show the Tableau comparison across nine agencies. Press **Esc**, then **D**, and search for `library_url`. Open that URL in Strategy to show the rebuilt Requests by Agency chart.
5. If the rebuild is still running when the slot ends, show the [original Strategy chart capture](../../outputs/runs/stress-alternate-count-field/dashboard/dashboard.png) and [recorded reconciliation](../../outputs/runs/stress-alternate-count-field/dashboard/validation/reconciliation.json). Use **F3** to show where the live run is.

Once a rebuild passes, a later fork can reuse its qualified model. Keep `meeting-cold-start` ready for the meeting if you want to show model creation live.

## Run a fresh copy from the TUI

Use this optional sequence during rehearsal or at the start of a **ten-minute slot**. To rebuild the four-panel meeting dashboard, filter **Migration runs** for `meeting-agency-backlog-live`. The prepared **Ready** run can start directly at step 2. The fresh run binds the qualified metric IDs and creates a dashboard under a new name. Use the recorded run's model plan and history to show the original additions.

1. From **Migration runs**, highlight the original **Passed** row and press **Enter** to open **Run stages**. Press **K**. At **New isolated run name (offline fork)**, enter `meeting-agency-backlog-live` for the meeting or `rehearsal-status-audit-practice` for rehearsal. If the name already exists, append a fresh suffix.
2. Wait for **Operation completed**. Press **Esc** to return to **Migration runs**. Press **/**, use **Ctrl+U** to clear the existing filter, and enter the new run name. Select the **Ready** row. Press **G**, then **Enter** at **Execute pending stages** to start the real Strategy run.
3. Press **F3** to see the operation output and **Esc** to return. To continue the talk while the job runs, change the filter back to the original run name and highlight the original **Passed** row. Use **E** to follow the timed sequence above.
4. When the new run shows **Passed**, select it, press **E**, and open **Reconciliation and layout checks**. Press **Esc**, then **D**, and search for `library_url` to open the fresh dashboard. If the job is still running near the end of the slot, finish with the saved meeting dashboard and its recorded checks.

## Show a recorded stage boundary

On the original passed meeting run, press **Enter** to open **Run stages**, then **H**. In **Saved boundaries**, use **↓** to choose `2  model  after`, then press **Enter**. Choose `model/deployment.json` and press **Enter** to read the saved metric IDs immediately after the model stage. Press **Esc** to return to the stages and **Esc** again for the run list. Use **E** when you want the current evidence and **H** when you want the version from a specific point in the run.

## Local assets and reproducibility

- Original rehearsal workbook and Tableau evidence are under `outputs/meeting/source/sources/rehearsal_status.twb` and `outputs/meeting/rehearsal_status/`.
- Meeting workbook and Tableau evidence are under `outputs/meeting/source_v2/sources/meeting_backlog.twb` and `outputs/meeting/meeting_backlog/`.
- Strategy screenshots and actual passed result are under the named run's `dashboard/`. The keys and all references are pinned in that run's `source/`.
- The source catalog is [meeting_workbooks.json](../../config/meeting_workbooks.json). The independent SQL is [rehearsal_status_references.sql](../../config/rehearsal_status_references.sql) and [meeting_backlog_references.sql](../../config/meeting_backlog_references.sql). The `mixed` route takes a profile with an approved base model, qualified previous extension, reference SQL in grain order, and a hash-bound manifest with one genuine Tableau crosstab per measure. The profile fields and UI recipe also work from the CLI.
- The [mixed dashboard qualification](../archive/MIXED_DASHBOARD_QUALIFICATION.md) explains the template and visual authoring recipe and records the conditional aggregate that failed at a second grain. The [modeling review draft](MODELING_REVIEW_DRAFT.md) describes which cases still require a human decision.
