package auth_test

import (
	"testing"

	"example.com/app/auth"
)

func TestT014_S1_Register(t *testing.T) {
	id, err := auth.Register("a@b.c")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if id == 0 {
		t.Error("expected non-zero id")
	}
}
