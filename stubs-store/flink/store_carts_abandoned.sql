-- Builds store.carts.abandoned: a shopper signed out with items still in the cart.
-- Run once in a Confluent Cloud Flink SQL workspace, AFTER backend/scripts/create_topics.py
-- (it registers the clickstream schema that has the cart_items column and the signed_out
-- event type; the backend also registers it at startup).
--
-- The cart reminder agent's Kafka trigger listens on this topic, so the agent runs only
-- for abandoned carts, not for every click on store.clickstream.events.
-- A completed order empties the cart, so a buyer who checks out and then signs out
-- has cart_value = 0 and is not included.
CREATE TABLE `store.carts.abandoned`
DISTRIBUTED BY (`key`) INTO 1 BUCKETS
WITH ('key.format' = 'raw', 'value.fields-include' = 'except-key')
AS
SELECT
  session_id AS `key`,
  event_id,
  session_id,
  account_id,
  company_name,
  cart_value,
  cart_items,
  event_time AS signed_out_at
FROM `store.clickstream.events`
WHERE event_type = 'signed_out'
  AND account_id IS NOT NULL
  AND cart_value > 0;
