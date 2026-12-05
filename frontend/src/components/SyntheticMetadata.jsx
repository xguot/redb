import { formatNumber } from "../lib/api";

function Fields({ rows }) {
  return (
    <dl>
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value == null || value === "" ? "Not recorded" : value}</dd>
        </div>
      ))}
    </dl>
  );
}

const measured = (value, unit) =>
  value == null ? null : `${formatNumber(value, 5)} ${unit}`;

export default function SyntheticMetadata({ structure }) {
  const metadata = structure?.synthetic_metadata;
  if (!metadata)
    return <p>No synthetic metadata is available for this structure.</p>;
  const { cell, experiment, refinement, citation, symmetry, authors } =
    metadata;
  return (
    <section
      className="synthetic-metadata"
      aria-label="Synthetic structure metadata"
    >
      <p className="detail-note">
        Generated demonstration metadata for {structure._id}. The authors and
        references are fictional. No experiment or refinement was performed.
      </p>
      <h3>Cell parameters</h3>
      <Fields
        rows={[
          ["Cell length a", measured(cell.a, "Å")],
          ["Cell length b", measured(cell.b, "Å")],
          ["Cell length c", measured(cell.c, "Å")],
          ["Angle α", measured(cell.alpha, "°")],
          ["Angle β", measured(cell.beta, "°")],
          ["Angle γ", measured(cell.gamma, "°")],
          ["Formula units Z", cell.formula_units],
          ["Recorded space group", symmetry.name],
          ["Space-group number", symmetry.number],
        ]}
      />
      <h3>Experiment and geometry generation</h3>
      <Fields
        rows={[
          ["Temperature label", experiment.temperature],
          ["Device description", experiment.device],
          ["Structure solution", refinement.solution],
          ["Refinement description", refinement.refinement],
        ]}
      />
      <h3>Fictional structure reference</h3>
      <Fields
        rows={[
          ["Title", citation.title],
          ["Year", citation.year],
          ["Volume", citation.volume],
          ["First page", citation.page_first],
          ["Language", citation.language],
        ]}
      />
      <h3>Fictional structure authors</h3>
      {authors.length ? (
        <ul>
          {authors.map((author, index) => (
            <li key={index}>
              {author.name}
              {author.affiliation ? ` — ${author.affiliation}` : ""}
            </li>
          ))}
        </ul>
      ) : (
        <p>No authors recorded.</p>
      )}
    </section>
  );
}
