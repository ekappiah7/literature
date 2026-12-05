JAKBRAIN Consult thesis support booking site with affiliate referrals

A website where students from any university or college book and pay for thesis and project work support, and where people who share a referral link earn a commission on the payments it brings in. It is separate from LitAssist and lives in this folder only.

What students see

A home page listing your services and prices, a booking form (service, contact details, research topic, preferred date and time, online or in person) and a Paystack checkout that takes MTN MoMo, Telecel Cash, AirtelTigo Money and cards. After paying they see a confirmation page and Paystack emails a receipt. The terms page makes clear the service is coaching and feedback, and students must tick that they understand this before paying.

How referrals work

People apply to be affiliates at yoursite/partner/join (or you add them yourself in the admin pages), and each gets a link such as yoursite/r/KOFI23. When a student opens it, the code is remembered on their phone or computer for 60 days. A student belongs to the first link they used, provided they had not already paid you before. Nobody earns on their own bookings (matched by email and phone number). Every payment on the student's first booking earns 10%, including later part payments on that booking. Payments on later bookings earn 5% for 12 months after the first payment. Commission is worked out on what you actually receive after the Paystack fee. Each commission waits 14 days before it becomes payable, and is cancelled if you mark the payment as refunded in that time. All of these numbers can be changed in Admin, Settings, and the public affiliate terms page updates itself to match.

What affiliates see (yoursite/partner)

Affiliates sign up with their WhatsApp number and mobile money details. By default you approve each application before their link starts working; this can be switched off in Settings. Once approved they log in to a dashboard with their link, a Share on WhatsApp button with a ready-made message, visits through their link, what is payable, on hold and already paid, and every payout. Students appear by initials only, never by name, contact details or research topic. Affiliates can update their mobile money details and password themselves. If they forget their password, you create a one-time password link in their admin page and send it to them on WhatsApp. The same link lets an affiliate you added yourself set their first password.

What you do in the admin pages (yoursite/admin)

Dashboard: money received, open bookings, applications waiting for review, and who is owed commission. Pay an affiliate with one click through Paystack (Send by Paystack, or Pay everyone due), or send the MoMo yourself and record its transaction ID.
Bookings: every paid booking, with the student's details and a WhatsApp button. Change the status as the work progresses. To take a part payment, enter an amount under Request another payment and send the student the link it creates.
Affiliates: approve or decline applications, add people, copy their links, create password links, and see clicks, referred students and what each has earned and been paid.
Services: each service has a price for diploma or bachelor's, master's and PhD students, and the student picks their level when booking. Services marked "Pay in two parts" (Data analysis and the full package to start with) take 50% at booking; open the booking in Admin and press "Create balance link" for the rest. Change prices, levels and the up-front share in Admin, Services and Admin, Settings.
Settings: commission rates, hold period, minimum payout, payout day, an optional discount for referred students, whether sign-ups need approval, and whether payouts run automatically.
Payments and commissions can be downloaded as CSV files for your records.

Before going live

Step 1. Create a Paystack account at paystack.com and complete business verification. Until verified, use the test secret key (starts with sk_test_) to try the whole flow with Paystack's test payments.
Step 2. Host the site. The simplest option is PythonAnywhere. A paid Hacker account (about 5 US dollars a month) is recommended, because free accounts can only contact an approved list of websites and cannot use your own domain name. Upload this booking folder, create a Flask web app pointing at wsgi.py, and run pip install -r requirements.txt in a Bash console.
Step 3. Copy .env.example to a file named .env in the booking folder on the server and fill it in: SECRET_KEY (a long random string), ADMIN_PASSWORD, PAYSTACK_SECRET_KEY, BASE_URL (your site address beginning with https), BUSINESS_NAME, CONTACT_PHONE and CONTACT_EMAIL. Never upload the .env file to GitHub.
Step 4. In the Paystack dashboard, under Settings, API Keys and Webhooks, set the webhook URL to your BASE_URL followed by /webhooks/paystack. This confirms payments even if a student closes the page before returning to your site.
Step 5. Make a test booking with the test key, check it appears in Admin, then switch to the live key (sk_live_).
Step 6. To pay affiliates through Paystack, ask Paystack to enable Transfers on your account, keep enough money in your Paystack balance to cover payouts, and turn off OTP for transfers (Settings, Preferences). Without these, use the manual MoMo option.
Step 7. For automatic payouts, set Pay everyone due automatically to Yes in Admin, Settings, then add a daily scheduled task on PythonAnywhere (Tasks tab) running: cd ~/booking && python3 -m flask --app wsgi pay-affiliates . It does nothing except on the payout day. Add --now to the end to pay everyone due immediately.
Step 8. Back up the database file (instance/booking.db) regularly, for example by downloading it once a week.

Running it on your own computer

Install Python 3.11 or newer, then in this folder run pip install -r requirements.txt, set ADMIN_PASSWORD (and PAYSTACK_SECRET_KEY to test payments), and run python wsgi.py. Open http://127.0.0.1:5000 and http://127.0.0.1:5000/admin.

For developers

Flask with SQLite. booking_app/logic.py holds the referral, commission and affiliate account rules, booking_app/payouts.py the Paystack transfers, booking_app/paystack.py the Paystack calls, and booking_app/public.py, partner.py and admin.py the pages. The styling follows the JAKBRAIN Plum Cream design system: plum for public pages, cream for the admin and affiliate dashboards, gold for lines only. Databases from stage one are upgraded automatically on start-up. Money is stored in pesewas. Run the tests with python -m pytest from this folder.

