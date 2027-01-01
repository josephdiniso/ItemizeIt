# Architecture

```mermaid
flowchart LR
    statement[/"Statement CSV"/]
    user(["User"])
    itemized[/"Itemized CSV"/]
    configjson[/"Card config JSON"/]
    browser(["Browser<br/>static/index.html, app.js"])

    subgraph itemizeit
        cli["cli.py<br/>argument parsing, review loop"]
        web["web.py<br/>local HTTP server, token, JSON API"]
        commands["commands.py<br/>translate input to Choose / Create / Skip / Quit / Invalid"]
        config["config.py<br/>validate card configs, JSON form"]
        csvio["csvio.py<br/>map columns, validate, duplicate keys, append export"]
        store["store.py<br/>import, categories, suggestions, export"]
    end

    db[("SQLite<br/>card_configs, statements, statement_rows,<br/>transactions, categories")]

    configjson <-- "load / show" --> cli
    cli --> config
    store --> config
    statement --> cli
    user -- "text input" --> cli
    cli -- "raw line" --> commands
    commands -- "command" --> cli
    user -- "clicks, keys" --> browser
    browser -- "JSON + token" --> web
    web -- "request" --> commands
    web --> store
    cli --> store
    store --> csvio
    store <--> db
    csvio --> itemized
```
