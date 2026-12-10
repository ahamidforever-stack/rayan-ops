# Store privacy answers and privacy policy: DRAFT for the director and the attorney

Status: draft only, not legal advice. The attorney must review it, and the director must confirm each statement is true for how the center really operates, before anything is entered in the Apple App Store or Google Play forms or published on a website. Facts below describe what the software does today (December 2026). If the software changes, this must be rechecked.

## 1. What the app handles

| Data | Why | Where it lives | Who can see it |
|---|---|---|---|
| Parent name, email, phone, language | Sign-in, contact, notices | The center's server | The parent; center staff who need it |
| Child name, schedule, daily care entries, incident reports | The service itself | The center's server | The child's family; center staff |
| Photos of children | Daily updates and announcements, only with the family's photo consent | The center's server (uploads folder) | Linked families (announcements: all enrolled families); staff |
| Messages between parent and teachers | Communication | The center's server | The family, teachers, the director and admin |
| Health information typed by the parent (allergies, medications, doctor) | Child safety | The center's server | The family; staff who care for the child |
| Uploaded records (immunization, physical form) | Licensing records | The center's server | The family; office, director, admin |
| Signed agreements (typed name, time, a record of the IP address) | Enrollment contract | The center's server | The family; office, director, admin |
| Invoices and payment status | Billing | The center's server; **card and bank details are entered only on Stripe's page and never reach the center's server** | The family; office, director, admin |
| Notification token for the phone (Firebase) | Sending notifications | The center's server; Google (Firebase) delivers the notification | The system only |
| Phone name given at sign-in (for example "iPhone") and last-used time | Letting the parent sign a phone out | The center's server | The parent; the system |
| Audit log (who did what, with ids and counts, never message text) | Security | The center's server | Director and admin |

Not collected: precise or approximate location, contacts, calendar, microphone, advertising identifier, browsing history, analytics about how the app is used. No advertising or tracking tools are included (rule in the developer handover).

## 2. Sharing with other companies

- **Stripe:** payments, on Stripe's own page.
- **Google (Firebase Cloud Messaging) and Apple:** only the phone's notification token and a fixed generic sentence such as "You have a new message." No names, amounts or message text.
- **Email provider (Postmark):** emails the center sends (daily report, invoices, receipts).
- **Hosting provider:** the server and backups.
- Nothing is sold. Nothing is shared for advertising.

## 3. Apple App Privacy answers (to confirm)

Data **linked to the user**, used only for **App Functionality**, not for tracking:
- Contact info: name, email address, phone number
- User content: photos or videos, other user content (messages, uploaded records)
- Health and fitness: **no** (the app is not a health app) but the attorney should decide whether the allergy and medication fields need to be declared under "Health" or "Sensitive info"; the cautious answer is to declare them
- Financial info: **no** (payments are handled by Stripe's page); purchases: invoices and payment status shown to the parent (declare as "Purchases" if the attorney agrees)
- Identifiers: user ID, device ID (the notification token)
- Usage data and diagnostics: none collected unless crash reporting is added later (then declare it)
- Tracking: **No**

## 4. Google Play Data safety answers (to confirm)

- Data collected: personal info (name, email, phone), photos, messages, health info as above (if declared), device identifiers (notification token)
- Data shared with third parties: notification token with Google (service provider); payment handled by Stripe outside the app
- Data encrypted in transit: yes (HTTPS only)
- Users can request deletion: yes, in the app (More, Close my account) and by contacting the center. State clearly that records the center must keep by law (child records, agreements, billing history) are not deleted by closing a login
- Independent security review: not claimed

## 5. Privacy policy draft (plain language)

**Rayan Academy parent app: privacy notice**

This app is run by Rayan Academy (Al Rayyan Academy Inc.), a licensed child care center in Coralville, Iowa. It lets families see their child's day, message teachers, sign forms, share records and pay invoices.

**What we collect.** Your name, email and phone; information about your child and their day at the center; photos taken at the center, only if you gave photo consent; messages you send; health information and records you choose to give us; agreements you sign; invoices and payment status. When you pay, you type your card or bank details on Stripe's page; we never see or store them. If you turn on notifications we store a code that lets your phone receive them.

**How we use it.** To care for your child, to communicate with you, to meet licensing and tax rules, to bill you, and to keep the app secure. We do not use it for advertising and we do not sell it.

**Who can see it.** You and the other adults you are linked with for your child. Teachers and office staff who need it for their work. The director and administrator, who can also read messages to make sure families get a timely and respectful answer. Our service providers see only what they need: Stripe for payments, Google and Apple to deliver a notification (a fixed sentence, never your child's name or message text), our email and hosting providers.

**Photos.** Photos of your child are shown only if you turned photo consent on, and you can turn it off at any time in the app. Turning it off hides existing photos from other families in the app, but we cannot take back a copy someone already saved.

**Notifications.** Notification text is always generic. You can switch each type off in the app, except urgent closure and safety notices.

**How long we keep it.** Child records, signed agreements and billing records are kept for the time licensing, tax and legal rules require [the attorney will fill in the periods]. Messages and photos are kept [period to be decided by the director and attorney].

**Your choices.** You can change your information, turn notifications and the daily email off, sign out any phone, and ask us to close your account (More, Close my account). Closing your account removes your sign-in and notification devices. We keep the records we must keep by law, and we will tell you if we decline a request and why.

**Children's information.** The app is for parents and guardians, not for children. We collect information about children only from their families and center staff, for the purposes above.

**Security.** Connections use HTTPS. Sign-in is protected against repeated guessing. Staff accounts use two-step sign-in. Access to children's information is limited by role, and important actions are logged.

**Contact.** [Center phone, email and address]. **Changes.** We will tell families in the app before making important changes. **Effective date:** [date].

## 6. Questions the attorney should answer

1. Retention periods for child records, agreements, billing, messages and photos (Iowa HHS child care rules, tax rules, the insurer).
2. Is a parent's account deletion request enough, or must the center also delete the family contact entry after the child leaves?
3. Does Iowa or federal law (for example COPPA does not apply to a service run for parents, but state privacy and breach rules may) require additional notices?
4. Do the allergy and medication fields count as "health" data for the store forms?
5. Should the policy name the email, hosting and Firebase providers?
6. What must the center do if there is a data breach, and who is notified?
