import type { Dataset } from "../api/client";

export function Datasets({ datasets }: { datasets: Dataset[] }) {
  return <>
    <h2>Datasets</h2>
    {datasets.length === 0 ? <p>No datasets.</p> : <table>
      <thead><tr><th>Name</th><th>Dataset ID</th></tr></thead>
      <tbody>{datasets.map(dataset => <tr key={dataset.id}>
        <td><a href={`#/datasets/${dataset.id}`}>{dataset.name}</a></td><td>{dataset.id}</td>
      </tr>)}</tbody>
    </table>}
  </>;
}
