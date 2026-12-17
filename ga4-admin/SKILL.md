---
name: ga4-admin
description: >-
  Creates and manages Google Analytics 4 configuration through the Admin API: custom dimensions and
  metrics, calculated metrics, key events, audiences, channel groups, event create/edit rules, data
  streams, retention, attribution, links. Use when asked to set up, change, archive or audit GA4
  settings. Not for running reports — use analytics-mcp for that.
---

# GA4 Admin

Tools from the `ga4-admin` MCP server: `list_methods`, `describe_method`, `describe_schema`, `call`.

1. **Workflow:** `list_methods(filter)` → `describe_method` → `call(dry_run=true)` → show the user the
   dry run → `call`. Never skip the dry run for writes.
2. **Property IDs:** resolve with `call("accountSummaries.list")`. Resource names look like `properties/123`.
3. **No duplicates:** `list` the collection before creating. A custom dimension's `parameterName` is
   unique and immutable.
4. **Patch:** `updateMask` = comma-separated camelCase names of the fields being changed. Never `*`.
5. **Read-only fields:** don't send fields marked "Output only" or `readOnly`.
6. **Destructive methods** (`delete`, `archive`, `cancel`, `submitUserDeletion`,
   `acknowledgeUserDataCollection`): ask the user, then re-call with `confirm=true`. Archiving a custom
   dimension or metric is irreversible and only frees quota.
7. **Verify writes** with `call("accounts.searchChangeHistoryEvents", params={"account": "accounts/<id>"}, body={...})`
   or a `get` on the resource.
8. **"Custom report" requests:** the Admin API cannot create Explorations or Library reports. Say so,
   build the building blocks (custom dimensions/metrics, calculated metrics, audiences, channel groups,
   key events, event rules), then run the report with `analytics-mcp`.
9. **Pagination:** re-call with `params.pageToken` = the response's `nextPageToken`.
10. **Intent → method keys:**
    - custom dimension: `properties.customDimensions.*`
    - custom metric: `properties.customMetrics.*`
    - calculated metric: `properties.calculatedMetrics.*`
    - key event: `properties.keyEvents.*` (not the deprecated `conversionEvents`)
    - audience: `properties.audiences.*`
    - channel group: `properties.channelGroups.*`
    - event rules: `properties.dataStreams.eventCreateRules.*`, `properties.dataStreams.eventEditRules.*`
    - retention: `properties.getDataRetentionSettings` / `properties.updateDataRetentionSettings`
    - enhanced measurement: `properties.dataStreams.getEnhancedMeasurementSettings` /
      `properties.dataStreams.updateEnhancedMeasurementSettings`
    - annotations: `properties.reportingDataAnnotations.*`
