# ga4-admin

An MCP server and skill that give an agent write access to Google Analytics 4 configuration. It is a
thin wrapper over the Google Analytics Admin API v1alpha, built from the API's discovery document at
startup, so every Admin method is available except user management (`accessBindings`). It pairs with
Google's read-only [analytics-mcp](https://github.com/googleanalytics/google-analytics-mcp), which runs
reports; this server does not.

Tools:

- `list_methods`: list Admin API methods, optionally filtered by substring.
- `describe_method`: parameters, request schema and response type for one method.
- `describe_schema`: expand a nested schema that `describe_method` truncated.
- `call`: execute a method. Supports `dry_run`; destructive methods need `confirm=true`.

## Requirements

`uv` on `PATH`, and the *Google Analytics Admin API* enabled in your Google Cloud project.

## Auth

The server uses Application Default Credentials with the
`https://www.googleapis.com/auth/analytics.edit` scope.

**Service account (recommended for unattended use).** Create a service account in a project with the
Admin API enabled, download its JSON key, add the service account email as **Editor** on the GA4
property or account, and set `GOOGLE_APPLICATION_CREDENTIALS=/path/key.json`.

**User ADC.** The official analytics-mcp README sets up ADC with your own OAuth desktop or web client
passed as `--client-id-file`. Use the same command with the edit scope:

```bash
gcloud auth application-default login \
  --scopes=https://www.googleapis.com/auth/analytics.edit,https://www.googleapis.com/auth/cloud-platform \
  --client-id-file=YOUR_CLIENT_JSON_FILE
```

ADC created for analytics-mcp with only `analytics.readonly` can read but every write returns 403.
Re-run the command above to add the edit scope.

## Restricting writes

Set `GA4_ADMIN_ALLOWED_PROPERTIES` to a comma-separated list of numeric property IDs, e.g.
`123456789,987654321`. Non-GET calls must then target only those properties; calls that target none
(such as `properties.create` or `accounts.patch`) are refused. Unset means no restriction.

## Install

As a plugin:

```bash
/plugin install ga4-admin@manishjain0-skills
```

Or manually:

```bash
claude mcp add ga4-admin \
  -e "GOOGLE_APPLICATION_CREDENTIALS=PATH_TO_CREDENTIALS_JSON" \
  -- uv run --directory /abs/path/ga4-admin ga4-admin-mcp
cp -r ga4-admin ~/.claude/skills/
```
