# IssueTick backend

## Support integration

The support-desk integration is served under `/api/integrations/support`. Configure it with:

```env
SUPPORT_INTEGRATION_TOKEN=
SUPPORT_TICKET_URL_BASE=
```

`SUPPORT_INTEGRATION_TOKEN` is the shared Bearer secret. When it is empty or shorter than 32 characters, the whole integration group returns 404.

`SUPPORT_TICKET_URL_BASE` is the public origin used to build ticket links as `{base}/tickets/{id}`. When it is empty, `FRONTEND_URL` is used instead.
