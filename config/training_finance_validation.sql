SELECT channel,
       SUM(billed_amount) AS revenue,
       COUNT(invoice_id) AS invoices
FROM billing.invoice_payments
GROUP BY channel
ORDER BY channel;
