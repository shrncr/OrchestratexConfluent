-- Builds logistics.orders.at-risk from the two logistics topics.
-- Run once in a Confluent Cloud Flink SQL workspace (it keeps running as a statement), AFTER
-- backend/scripts/create_topics.py: on a fresh cluster that script registers the two logistics
-- schemas this query reads. Without them Flink sees only raw key/value bytes and the columns
-- below don't exist.
-- The store backend writes to both source topics; see README "Logistics topics and at-risk orders".
CREATE TABLE `logistics.orders.at-risk`
DISTRIBUTED BY (`key`) INTO 1 BUCKETS
WITH ('key.format' = 'raw', 'value.fields-include' = 'except-key')
AS
SELECT
  CAST(o.order_id AS STRING) AS `key`,
  o.order_id,
  o.customer_id,
  o.sku,
  o.quantity,
  o.order_value,
  o.warehouse_id,
  s.shipment_id,
  s.carrier,
  CAST(s.delay_reason AS STRING) AS delay_reason,
  o.promised_delivery_at,
  s.estimated_delivery_at,
  TIMESTAMPDIFF(HOUR, o.promised_delivery_at, s.estimated_delivery_at) AS hours_late,
  CASE
    WHEN o.order_value >= 10000 THEN 'HIGH'
    WHEN o.order_value >= 2500 THEN 'MEDIUM'
    ELSE 'LOW'
  END AS priority,
  s.event_time AS detected_at
FROM `logistics.orders.created` o
JOIN `logistics.shipments.status-changed` s
  ON o.order_id = s.order_id
WHERE s.status = 'DELAYED'
  AND s.estimated_delivery_at > o.promised_delivery_at;
