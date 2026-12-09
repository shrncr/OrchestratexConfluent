# Demo video script: Confluent + watsonx Orchestrate

About 9 minutes of talking, plus the waits you cut out in editing.

How to read this script:
- **DO** lines are what you click.
- **SAY** lines are what you read out, word for word.
- **CUT** marks a wait to trim in editing. Don't talk over it.

The scenes follow the order of the lab guide: the store and Confluent first, then one scene per agent.

---

## Before you record

1. **Send demo emails to your real inbox.** Re-import with your real inbox (`--keep-credentials --lab-inbox <your address>`), then redeploy all three agents.
2. **Check the three triggers:**

   | Agent | Trigger topic |
   |---|---|
   | Order Placed | `logistics.orders.created` |
   | Late Order Resolution | `logistics.orders.at-risk` |
   | Cart Reminder | `store.carts.abandoned` |

3. **Do one full rehearsal.** It shows how long each agent takes and proves Gmail and Slack work.
4. **Start fresh:**
   - Restart the backend and check that the log says `Connected to Kafka; topics present.`
   - On `/presenter`, click **Reset session**, then **Clear log**.
   - In Gmail and Slack, archive the emails and posts from your rehearsal.
5. **Open these browser tabs, in this order:**
   1. Diagram (`demo-architecture.drawio`, exported as PNG)
   2. Store, `localhost:5173`
   3. Presenter, `localhost:5173/presenter`
   4. Confluent Cloud, on the Topics list
   5. Orchestrate, on the agents list
   6. Gmail
   7. Slack, a channel used only for this demo
6. **Keep secrets off screen:**
   - the `.env` file
   - the API keys page
   - the trigger connection form
7. **Make it readable:**
   - Zoom the browser to 125%.
   - Turn off notifications.

---

## Scene 1: Opening (30 s)

**DO:** Show the diagram, full screen.

**SAY:**
> Every time you click in an online store, something happens. You look at a product. You add it to your cart. Maybe you walk away.
>
> Most companies collect those clicks and look at them later, in a report, next week.
>
> In this demo, we act on them right away.
>
> The demo has three parts.

**DO:** Point at each column of the diagram as you name it.

**SAY:**
> First, the web store. It's a made-up shop that sells IT hardware to businesses. Every time a buyer clicks, adds to the cart or places an order, the store sends an event.
>
> Second, Confluent. That's where the events land, on Kafka topics. Flink, running inside Confluent, watches those events and picks out the ones that matter, like a cart left behind or an order running late.
>
> Third, watsonx Orchestrate. Its AI agents receive those events and decide what to do. Send an email. Alert a sales rep. Or call in a human.
>
> Three situations, three agents. An order is placed. An order runs late. A buyer leaves with a full cart. Let's watch all three.

---

## Scene 2: The store makes events (1 min)

**DO:** Open the **Store** tab.

**SAY:**
> This is the store, Stubs Technology Supply. Everything in it is fictional: the products, the companies, the people.

**DO:** Click **Sign in as…** and choose **Halvorsen Freight Systems**.

**SAY:**
> I'll sign in as Halvorsen Freight Systems. They're a Strategic account, one of the store's biggest customers. Remember that. It matters later.

**DO:** Open **Rack Servers**, then the **Keystone 2U Dual-Socket Server**.

**DO:** Switch to the **Presenter** tab and point at the event log.

**SAY:**
> Every one of those clicks was just sent to Kafka. This page shows the events as the store sends them.

**DO:** In **Confluent**, open `store.clickstream.events`, then the **Messages** tab.

**SAY:**
> And here they are, in Confluent. Each message is one action: who did it, what page, what product. Every message has a schema in Schema Registry, so anything that reads this topic knows exactly what the fields are.
>
> No batch job, no nightly export. Each click is a message, about a second later.

---

## Scene 3: Order placed (2 min)

**DO:** Back in the **Store**, set the quantity to **2**, then click **Add to cart**.

**DO:** Open the cart, check out, and click **Place order for $41,800**.

**SAY:**
> Now Halvorsen buys two of those servers. Forty-one thousand eight hundred dollars.

**DO:** In **Confluent**, open `logistics.orders.created`, then the **Messages** tab.

**SAY:**
> The order shows up on a second topic, logistics dot orders dot created. Our first agent, the Order Placed Agent, is listening to this topic through an Orchestrate Kafka trigger. Nobody had to write a consumer. When a message lands, the agent runs.

**CUT:** Wait for the agent run.

**DO:** In **Orchestrate**, open the **Order Placed Agent** and show its latest run.

**SAY:**
> Here's what it did. It looked up the account. It sent the customer a confirmation. And because Halvorsen is a Strategic account, it decided the sales rep should know too.

**DO:** Open **Gmail** and open the confirmation email.

**SAY:**
> Here's the confirmation. Since the customer is made up, every demo email comes to my inbox. The first line shows who it would really go to.

**DO:** Open **Slack**.

**SAY:**
> And here's the alert for Dana Whitlock, the account rep, with a suggested next step. That's the agent deciding, not a rule I wrote for this one order. A small order from a smaller customer gets the email and no alert.

---

## Scene 4: The order runs late (2 min 30 s)

**DO:** Open the **Presenter** tab. Under **Delay a shipment**, leave **48** hours and click **Delay latest order (48h)**.

**SAY:**
> Now something goes wrong. The carrier says Halvorsen's servers will be forty-eight hours late.
>
> The store sends a shipment update to a third topic. But that update alone doesn't say whether anything is late. The order has the promised date. The shipment has the new estimate. They're two separate topics.

**DO:** In **Confluent**, open the SQL workspace with the at-risk query (the one that starts ``` CREATE TABLE `logistics.orders.at-risk` ```). Scroll to the `JOIN … ON o.order_id = s.order_id` line.

**SAY:**
> This is where Flink comes in. This is a SQL query, but it's running on Flink, and it never stops. It joins the two topics on the order ID. When a shipment will arrive after the promised date, it writes one record to a new topic: logistics dot orders dot at risk. It also sets a priority from the order's value. Anything over ten thousand dollars is high.

**DO:** Open `logistics.orders.at-risk`, then the **Messages** tab.

**SAY:**
> There's our late order, priority high.

**CUT:** Wait for the agent run.

**DO:** In **Orchestrate**, open the **Late Order Resolution Agent** and show its latest run.

**SAY:**
> The Late Order Resolution Agent has three options. It can ship from another warehouse. It can tell the customer and give a credit. Or it can hand the problem to a person.
>
> For a high-value order from a Strategic customer, we don't want an agent acting on its own. So it worked out what it would do, and escalated instead.

**DO:** Open **Slack** and show the escalation post.

**SAY:**
> Here's the escalation, with the agent's recommendation. A person makes the call, but the homework is already done.

### Optional: the agent handles it on its own (1 min)

**DO:** On the **Presenter** tab, run the **Small purchase** journey. Pellham Tool & Die buys one $3,150 switch.

**DO:** When the journey finishes, click **Delay latest order (48h)** again.

**SAY:**
> Let's run that again with a small order. Pellham Tool & Die bought one network switch, and it's late too.

**CUT:** Wait for the agent run.

**DO:** Show the agent run and its final JSON result: action `EXPEDITE`, with the new delivery time.

**SAY:**
> This time it's a smaller order, so the agent handles it on its own. It found the switch in our Tampa warehouse and shipped it from there, in time for the promised date. The customer gets their switch on time, so there's nothing to apologize for. No email, no credit, no human needed.

---

## Scene 5: The abandoned cart (2 min)

**DO:** Open the **Store** tab. Click **Sign in as…** and choose **Brightwater Regional Health**.

**SAY:**
> Last situation. This is Brightwater Regional Health, a hospital system. Another Strategic account.

**DO:** Add two **Vaultline Hybrid Storage Arrays** to the cart.

**SAY:**
> They add two storage arrays to the cart. Forty-five thousand two hundred dollars.

**DO:** Open the account menu and click **Sign out**.

**SAY:**
> And then they leave. They sign out without buying.

**DO:** In **Confluent**, show the `signed_out` message in `store.clickstream.events`.

**SAY:**
> We could point an agent at the clickstream topic. But it gets a message for every single click, so the agent would run on every page view. That's expensive and noisy.

**DO:** Open the SQL workspace with the abandoned-cart query (the one that starts ``` CREATE TABLE `store.carts.abandoned` ```) and point at its `WHERE` clause. Then open the `store.carts.abandoned` topic.

**SAY:**
> So Flink filters it first. This query runs on Flink and keeps only sign-outs with something still in the cart. Out of all those clicks, we get exactly one record: an abandoned cart, with the items and the total.

**CUT:** Wait for the agent run.

**DO:** Show the **Cart Reminder Agent** run, then the reminder in **Gmail**.

**SAY:**
> The Cart Reminder Agent emails the buyer a reminder, listing exactly what they left behind.

**DO:** Open **Slack**.

**SAY:**
> And because it's a Strategic account with a big cart, the rep gets a heads-up too. That's a sale someone can still save, today, not next week.

---

## Scene 6: Close (30 s)

**DO:** Show the diagram again.

**SAY:**
> So, three moments in a customer's day. An order placed. An order running late. A cart left behind.
>
> Confluent turned every click into a stream of events. Flink found the ones that matter. And Orchestrate agents decided what to do about each one, on their own when it was safe, and with a human when it wasn't.
>
> No consumer code. No dashboards to watch. Just events, and agents that act on them.
>
> Everything you saw is in the lab guide, so you can build it yourself.

---

## If something goes wrong while recording

| Problem | Fix |
|---|---|
| A live click goes wrong | On the **Presenter** page, run **High-value abandon** (scene 5) or **Late shipment** (scene 4). Each one rebuilds that scene by itself. Then cut to the result. |
| No email arrives | Check that the agent run shows the email as `sent`. If it shows `failed`, show the Slack part on camera and fix Gmail afterwards. |
| An agent never runs | Check that its trigger is on the right topic and that the agent is deployed. |
| A page says DRY RUN | A `.env` value is missing. Restart the backend once you've fixed it. |
