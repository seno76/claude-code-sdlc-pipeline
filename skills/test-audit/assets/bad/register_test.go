package auth_test

import (
	"testing"

	"example.com/app/auth"
)

func TestT014_S1_NoAssert(t *testing.T) {
	_, _ = auth.Register("a@b.c")
}

func TestT014_S2_Empty(t *testing.T) {
}

func TestT014_S3_MocksSelf(t *testing.T) {
	m := NewMockRegistrar(t)
	m.On("Register").Return(1, nil)
	var r auth.Registrar = m
	if _, err := r.Register("x"); err != nil {
		t.Fatal(err)
	}
}
