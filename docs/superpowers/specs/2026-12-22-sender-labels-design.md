# Sender labels on emails (agreed 22 Dec 2026)

**Want:** the Timeline, the job context file and the board's task emails show who sent each email, to whom, and what
they are (client, council, solicitor...), with our staff named by first name.

**Picked:** code builds the label from the email's own headers (not the AI: it can get a name wrong, and only changes
a card when it is rewritten). Label: "Jane Tucker (client) → Luke". Tasks still say surveyor or admin, never a name.

**Limits:** emails older than the mail store, and hand-written card history rows, have no label. AI-written card
history lines get theirs when the card is next rewritten.
