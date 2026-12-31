# Architecture

```mermaid
flowchart LR
    statement[/"Statement CSV"/]
    user(["User"])
    itemized[/"Itemized CSV"/]
    configs[/"Card configs (JSON)"/]
    ui["UI (planned)"]

    subgraph itemizeit
        cli["cli.py<br/>argument parsing, review loop"]
        commands["commands.py<br/>translate input to Choose / Create / Skip / Quit / Invalid"]
        config["config.py<br/>load and validate card configs"]
        csvio["csvio.py<br/>map columns, validate, duplicate keys, append export"]
        store["store.py<br/>import, categories, suggestions, export"]
    end

    db[("SQLite<br/>statements, statement_rows,<br/>transactions, categories")]

    configs --> config
    config --> cli
    statement --> cli
    user -- "text input" --> cli
    cli -- "raw line" --> commands
    commands -- "command" --> cli
    ui -. "commands" .-> store
    cli --> store
    store --> csvio
    store <--> db
    csvio --> itemized
```
