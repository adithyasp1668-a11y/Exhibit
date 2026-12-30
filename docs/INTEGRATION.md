# Connect an application to Exhibit

Each step works without the ones after it.

| Step | What you do | What you get |
|---|---|---|
| 1. Telemetry | Set `PROMETHEUS_URL`, `LOKI_URL` and `JAEGER_URL`, and read-only Kubernetes access | Investigations cite your metrics, logs, traces and changes |
| 2. Alerts | Point Alertmanager to `/api/alerts/alertmanager` with `ALERTMANAGER_TOKEN` | Incidents open without a person |
| 3. Code | `EXHIBIT_SOURCE_REPOS=checkout=owner/repository`, and `EXHIBIT_V2_GITHUB_TOKEN` with read access | A cause can point to exact lines at an exact commit |
| 4. Pull requests | `EXHIBIT_GITHUB_WRITE_TOKEN`: a fine-grained token for these repositories, with contents and pull requests set to write | An approved code fix becomes a pull request |
| 5. Check after deployment | `EXHIBIT_SERVICE_HEALTH=checkout=https://shop.example/api/health` | Exhibit sees whether the fix is really running |
| 6. Business steps | Under **Data sources**, create a key. Send each step of an order to `/api/v2/events` ([example](../examples/v2/README.md)) | An incident says how many orders are stuck, not just which server failed |

Without real telemetry, leave `EXHIBIT_SIMULATOR_URL` as it is. The site then says "Practice data".

## Report the running version

Step 5 needs the commit in the health answer. In an Express application on Render:

```js
app.get('/api/health', (_, res) => res.json({ status: 'ok', commit: process.env.RENDER_GIT_COMMIT }));
```

Without it, Exhibit answers "Could not be told" and never guesses.

## From an alert to a deployed fix

1. Exhibit collects the evidence and the code, and Gemini names a cause with citations.
2. A reviewer accepts, corrects or rejects it.
3. The reviewer enters the change under **Fix in the code** and starts the dry run. It shows the exact difference and changes nothing.
4. A second person approves or blocks it. Approval opens the pull request.
5. Your own tests run. A person merges, and your pipeline deploys.
6. **Check the service again** reads the code, the health address and the running version.
7. Someone repeats what the customer did and records the result. Exhibit refuses "It works again" while the old version is still running.

## Before you connect a real shop

- Protect the default branch, so nobody can merge without a review and passing tests.
- The code passages and telemetry of an incident go to the AI provider, with secrets removed by pattern. Connect only what you may share.
- Use a server with a permanent disk. On Render's free plan, every restart erases the incidents and the memory.
