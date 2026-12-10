# docs/

Project documentation: product backlog, architecture decisions, project board
rules, hardware setup and any other long-form notes. The
[GitHub wiki](https://github.com/Mirenlepee/IoT_Final_Project/wiki) has a short
page on each topic, with links back to these documents.

| Document | Contents |
|---|---|
| [architecture.md](architecture.md) | Components, where they run, telemetry and game flows, MQTT topics, sensor reading JSON and decision records (#13) |
| [hardware.md](hardware.md) | Hardware inventory, Grove Base Hat port allocation, I2C/ADC maps and assembly checklist — the single source of truth for wiring (#6) |
| [raspberry-pi-setup.md](raspberry-pi-setup.md) | Preparing the Raspberry Pi 5: OS, network, Python, GPIO libraries, wiring and the environment check (#5) |
| [game-design.md](game-design.md) | Game rules, scoring and worked examples (#4) |
| [conditions.md](conditions.md) | The good / fair / poor walk verdict: thresholds, combination rule and where it is used (#21) |
| [actuator-rules.md](actuator-rules.md) | How the walk conditions drive the LED and the buzzer (#22) |
| [openapi.json](openapi.json) | The OpenAPI document of the whole API, exported from the code (#43). Read it rendered at `/docs` when the API runs |
| [api-contract.md](api-contract.md) | HTTP contract of the game endpoints shared by the API and the web UI: sessions, guesses, leaderboard, spots, errors (#27, #28, #34) |
| [external-data.md](external-data.md) | Third-party data sources and how to call them (#30) |
| [product-backlog.md](product-backlog.md) | Vision, personas, user stories, MoSCoW cut line and sprint plan (#3) |
| [qa.md](qa.md) | End-to-end QA checklist, results of the laptop run, known bugs and risks for v1.0 (#47) |
| [demo.md](demo.md) | Script of the 15-minute demonstration, backup plan, what to carry and the questions to practise (#50) |
| [release-notes-v1.0.md](release-notes-v1.0.md), [releasing.md](releasing.md) | What is in `v1.0`, its limitations, and the steps to tag and publish it (#48) |
| [project-board.md](project-board.md) | GitHub Projects board: views, statuses, automations and rules (#2) |
| [sprint-review-2.md](sprint-review-2.md) | Sprint Review 2: demo script, sprint status, retrospective and Sprint 3 plan (#32) |
| [schemas/](schemas/) | JSON Schema of the sensor reading and an example |
| [samples/](samples/) | Responses saved from the external data sources |
| [images/](images/) | Screenshots of the web UI used by the README |
