require('dotenv').config();
const express = require('express');
const { Pool } = require('pg');
const crypto = require('crypto');

const app = express();
app.use(express.json());

const pool = new Pool({
    connectionString: process.env.DATABASE_URL
});

// 1. INGRESS: Receives external invoices and sends them to Python
app.post('/webhook/invoices', (req, res) => {
    const { vendor, line_items, subtotal, tax, total } = req.body;

    // Validate fields are present in JSON body
    if (vendor === undefined || line_items === undefined || subtotal === undefined || tax === undefined || total === undefined) {
        return res.status(400).json({ error: "Missing required fields in invoice payload" });
    }

    // Read or generate Idempotency-Key
    let idempotencyKey = req.headers['idempotency-key'] || req.headers['Idempotency-Key'];
    if (!idempotencyKey) {
        // Fallback: Generate UUID
        idempotencyKey = crypto.randomUUID();
    }

    // Immediately respond to client within 1 second
    res.status(200).json({ status: "received", idempotency_key: idempotencyKey });

    // Asynchronously log the raw event to database and forward to FastAPI
    (async () => {
        let isUnique = true;
        try {
            await pool.query(
                'INSERT INTO events (idempotency_key, payload) VALUES ($1, $2)',
                [idempotencyKey, req.body]
            );
        } catch (err) {
            if (err.code === '23505') {
                console.log('duplicate event, skipped');
                isUnique = false;
            } else {
                console.error('Database error storing event:', err);
                isUnique = false;
            }
        }

        // Only forward to FastAPI if it was a new unique event
        if (isUnique) {
            try {
                // Forward the request to process-invoice endpoint on FastAPI (port 8000)
                await fetch('http://127.0.0.1:8000/api/process-invoice', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Idempotency-Key': idempotencyKey
                    },
                    body: JSON.stringify(req.body)
                });
            } catch (fetchErr) {
                console.error('Error forwarding webhook to FastAPI:', fetchErr.message);
            }
        }
    })();
});

// 2. EGRESS: Receives the final approval decision from Python
app.post('/webhook', (req, res) => {
    console.log('\n==================================');
    console.log('[Webhook Received] Successfully caught the approval!');
    console.log('Payload Data:', req.body);
    console.log('==================================\n');

    res.status(200).json({ status: 'Success! Webhook received.' });
});

const PORT = process.env.PORT || 3000;
app.listen(PORT, () => {
    console.log(`Webhook Express server running on port ${PORT}`);
});