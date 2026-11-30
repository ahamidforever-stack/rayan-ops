# Email setup checklist (needed before real sending)

1. Choose the provider (Postmark is implemented). Set `ENV=production`, `EMAIL_PROVIDER=postmark`, `POSTMARK_TOKEN`.
2. On the `rayanacademy.net` DNS, add the provider's SPF include, DKIM record and a DMARC record (start with `p=none`, move to `quarantine` after a clean week).
3. Verify `admission@` and `support@` as sender signatures.
4. Keep Settings > `test_mode` ON and add 1 to 2 internal addresses to `test_mode_recipients`. Send the dry-run and a real test to those addresses.
5. Only when the director has approved every template and checked a test email: turn `test_mode` off (admin only).
6. Add the logo and signature line to the templates (director to provide).
