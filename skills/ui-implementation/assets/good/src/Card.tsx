import React from "react";
import "./card.css";
export function Card({ title }: { title: string }) {
  return (
    <article className="card" aria-busy="false">
      <h2>{title}</h2>
      <button type="button" aria-label="Удалить позицию" className="btn btn--ghost">×</button>
    </article>
  );
}
