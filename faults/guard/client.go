package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net"
	"net/http"
	"time"

	"go.opentelemetry.io/otel/trace"
)

const transactionHeader = "x-exibit-transaction-id"

var guardHTTP = &http.Client{
	Timeout: 2 * time.Second,
	Transport: &http.Transport{
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", "/run/exibit/guard.sock")
		},
	},
}

// The socket only exists in the opt-in single-node lab profile. No request
// bodies, shopper data or payment details go to the journal.
func recordStep(ctx context.Context, id, step, ref string, cents int64) error {
	if id == "" {
		return nil
	}
	body, err := json.Marshal(map[string]any{
		"id": id, "trace": trace.SpanContextFromContext(ctx).TraceID().String(),
		"step": step, "ref": ref, "cents": cents,
	})
	if err != nil {
		return err
	}
	resp, err := guardHTTP.Post("http://local/step", "application/json", bytes.NewReader(body))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusConflict && step == "dispatch" {
		return errRejected
	}
	if resp.StatusCode != http.StatusNoContent {
		return errors.New("lab journal unavailable or step refused")
	}
	return nil
}

var errRejected = errors.New("shipment rejected before dispatch")
