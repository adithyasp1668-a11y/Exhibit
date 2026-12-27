"""Modify only a temporary export of the pinned Online Boutique revision."""
from pathlib import Path


def replace(source, old, new):
    if source.count(old) != 1:
        raise SystemExit(f"Unexpected source at {old[:48]}")
    return source.replace(old, new)


checkout = Path("checkoutservice/main.go")
s = checkout.read_text()
s = replace(s, 'import (', 'import (\n\t"strings"\n\t"google.golang.org/grpc/metadata"')
s = replace(s, 'log.Infof("[PlaceOrder]', '''labID := ""
	if strings.HasPrefix(req.UserId, "exibit-") {
		labID = strings.TrimPrefix(req.UserId, "exibit-")
		if labID == "" || req.UserCurrency != "USD" || recordStep(ctx, labID, "start", "", 0) != nil {
			return nil, status.Error(codes.FailedPrecondition, "unregistered lab purchase")
		}
		ctx = metadata.AppendToOutgoingContext(ctx, transactionHeader, labID)
		log = log.WithField("transaction_id", labID)
	}
	log.Infof("[PlaceOrder]''')
s = replace(s, 'txID, err := cs.chargeCard', '''// Synthetic test shopper uses USD. Convert nanos without floating point.
	cents := total.Units*100 + (int64(total.Nanos)+5000000)/10000000
	if recordStep(ctx, labID, "cart", "", cents) != nil {
		return nil, status.Error(codes.Unavailable, "cart check unavailable")
	}
	txID, err := cs.chargeCard''')
s = replace(s, 'return "", fmt.Errorf("could not charge the card: %+v", err)', '''// The pinned demo sets 400 on explicit card-validation failures.
		if md, ok := metadata.FromOutgoingContext(ctx); ok {
			if ids := md.Get(transactionHeader); len(ids) == 1 {
				outcome := "payment_unknown"
				if status.Code(err) == codes.InvalidArgument || status.Code(err) == codes.Code(400) {
					outcome = "declined"
				}
				_ = recordStep(ctx, ids[0], outcome, "", 0)
				return "", status.Error(codes.Unavailable, "payment did not complete")
			}
		}
		return "", fmt.Errorf("could not charge the card: %+v", err)''')
s = replace(s, 'log.Infof("payment went through', '''if recordStep(ctx, labID, "paid", txID, 0) != nil {
		return nil, status.Error(codes.Unavailable, "payment requires reconciliation")
	}
	log.Infof("payment went through''')
s = replace(s, 'shippingTrackingID, err := cs.shipOrder', '''if recordStep(ctx, labID, "shipping", "", 0) != nil {
		return nil, status.Error(codes.Unavailable, "shipping requires reconciliation")
	}
	shippingTrackingID, err := cs.shipOrder''')
s = replace(s, 'return nil, status.Errorf(codes.Unavailable, "shipping error:', '''// Never convert a timeout into an explicit pre-dispatch rejection.
		_ = recordStep(ctx, labID, "unknown", "", 0)
		return nil, status.Errorf(codes.Unavailable, "shipping error:''')
s = replace(s, 'resp := &pb.PlaceOrderResponse', '''if recordStep(ctx, labID, "confirmed", shippingTrackingID, 0) != nil {
		return nil, status.Error(codes.Unavailable, "confirmation requires reconciliation")
	}
	resp := &pb.PlaceOrderResponse''')
checkout.write_text(s)

shipping = Path("shippingservice/main.go")
s = shipping.read_text()
s = replace(s, 'import (', 'import (\n\t"google.golang.org/grpc/metadata"')
s = replace(s, 'shippingLog(ctx).Info("[ShipOrder] received request")', '''labID := ""
	if ids := metadata.ValueFromIncomingContext(ctx, transactionHeader); len(ids) > 0 {
		if len(ids) != 1 || ids[0] == "" {
			return nil, status.Error(codes.InvalidArgument, "invalid transaction metadata")
		}
		labID = ids[0]
	}
	entry := shippingLog(ctx)
	if labID != "" {
		entry = entry.WithField("transaction_id", labID)
	}
	entry.Info("[ShipOrder] received request")
	// Only the exact, single-item v1 synthetic fixture is replayable. Never
	// forward arbitrary shopper addresses or request bodies to the journal.
	fixture := ""
	if a := in.GetAddress(); labID != "" && a != nil && len(in.Items) == 1 &&
		in.Items[0].GetQuantity() == 1 && a.StreetAddress == "1 Test Street" &&
		a.City == "Mountain View" && a.State == "CA" && a.Country == "United States" && a.ZipCode == 94043 {
		fixture = "v1:" + in.Items[0].GetProductId()
	}
	if err := recordStep(ctx, labID, "dispatch", fixture, 0); err != nil {
		entry.Error("[ShipOrder] dispatch refused")
		if err == errRejected {
			return nil, status.Error(codes.FailedPrecondition, "shipment rejected")
		}
		return nil, status.Error(codes.Unavailable, "could not verify dispatch")
	}''')
s = replace(s, 'defer shippingLog(ctx).Info("[ShipOrder] completed request")', '')
s = replace(s, 'id := CreateTrackingId(baseAddress)', '''id := CreateTrackingId(baseAddress)
	if recordStep(ctx, labID, "shipped", id, 0) != nil {
		return nil, status.Error(codes.Unavailable, "dispatch requires reconciliation")
	}
	entry.Info("[ShipOrder] completed request")''')
shipping.write_text(s)
