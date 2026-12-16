## Schedules

Every `--cron` flag takes an AWS EventBridge schedule expression: six space-separated fields, minutes first (`minutes hours day-of-month month day-of-week year`). It is neither five-field Unix crontab nor the seconds-first six-field dialect of Quartz and cron-parser. Exactly one of day-of-month and day-of-week must be `?`, the other a real value. Schedules fire in UTC. `0 12 ? * * *` runs daily at noon UTC. `rate(...)` expressions such as `rate(1 hour)` also work. See [Schedules](/docs/functions/schedules).
