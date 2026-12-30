// Instrument the lab's ShippingService with the same OTLP transport as checkout.
package main

import (
	"context"
	"os"

	"github.com/sirupsen/logrus"
	"go.opentelemetry.io/contrib/instrumentation/google.golang.org/grpc/otelgrpc"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracegrpc"
	"go.opentelemetry.io/otel/propagation"
	sdk "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/trace"
	"google.golang.org/grpc"
)

func shippingTracing() grpc.ServerOption {
	exporter, err := otlptracegrpc.New(context.Background(),
		otlptracegrpc.WithEndpoint(os.Getenv("COLLECTOR_SERVICE_ADDR")),
		otlptracegrpc.WithInsecure())
	if err != nil {
		log.Fatal(err)
	}
	otel.SetTextMapPropagator(propagation.TraceContext{})
	otel.SetTracerProvider(sdk.NewTracerProvider(sdk.WithBatcher(exporter)))
	return grpc.StatsHandler(otelgrpc.NewServerHandler())
}

func shippingLog(ctx context.Context) *logrus.Entry {
	return log.WithField("trace_id", trace.SpanContextFromContext(ctx).TraceID().String())
}
