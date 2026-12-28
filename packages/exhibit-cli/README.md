# Exhibit CLI

Use Node.js 22 or newer. From the Exhibit checkout, build an npm tarball locally.

```sh
cd /path/to/Exhibit
npm pack ./packages/exhibit-cli
```

From the CustomWorks repo, install that tarball and open the guided setup.

```sh
npm install --no-save --package-lock=false /path/to/Exhibit/exhibit-cli-0.1.4.tgz
npx exhibit
```

Paste your staging workspace key into the hidden prompt and press Enter.
The CLI uses the existing service name, package name or project directory
and sends a test snapshot before saving the non-secret settings.

For scripted setup, use `npx exhibit init --service checkout-api`.
The CLI uses hosted Exhibit automatically. The generated `exhibit.json` stores
the service name. For self-hosted deployments, pass `--url` to `init` with
your backend origin. Existing configurations retain their URL.

Create a **staging** workspace key in Exhibit under **Data sources → API keys**,
then supply it as `EXHIBIT_API_KEY`. For Bash or Zsh, paste it into a hidden prompt.

```sh
printf 'Exhibit API key: '
read -rs EXHIBIT_API_KEY
printf '\n'
export EXHIBIT_API_KEY
npx exhibit connect
```

Connect sends a snapshot with empty metrics and checks that Exhibit stored it.
Use a staging key because the check writes a snapshot. `npx exhibit doctor`
checks local settings, and `npx exhibit doctor --send` repeats the intake check.
Store the key in your worker or hosting platform's server-side secrets for
deployed use.

To send measured metrics, call the CLI from your monitoring job with your
measurements. For example:

```sh
npx exhibit snapshot --rps 12.5 --error-percent 0.8 --p95-ms 240
```

The snapshot command sends one sample. Schedule it in an existing monitoring
job if you want periodic uploads. The CLI does not collect raw logs or traces.
