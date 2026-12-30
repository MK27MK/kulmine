const table = document.querySelector('#invoices');
const body = table.tBodies[0];
const filter = document.querySelector('#filter');
const outstanding = document.querySelector('#outstanding');

function cellText(row, column) {
  return row.cells[column].textContent.trim();
}

function updateOutstanding() {
  let sum = 0;
  for (const row of body.rows) {
    if (!row.hidden && row.classList.contains('open')) {
      sum += parseFloat(cellText(row, 3));
    }
  }
  outstanding.textContent = sum.toFixed(2);
}

function applyFilter() {
  const wanted = filter.value.trim().toLowerCase();
  for (const row of body.rows) {
    row.hidden = !cellText(row, 2).toLowerCase().includes(wanted);
  }
  updateOutstanding();
}

function sortBy(button) {
  const column = Number(button.dataset.column);
  const isAscending = button.dataset.order !== 'ascending';
  const rows = [...body.rows].sort((first, second) => {
    const [a, b] = [cellText(first, column), cellText(second, column)];
    return button.dataset.type === 'number' ? parseFloat(a) - parseFloat(b) : a.localeCompare(b);
  });
  body.append(...(isAscending ? rows : rows.reverse()));
  button.dataset.order = isAscending ? 'ascending' : 'descending';
}

filter.addEventListener('input', applyFilter);
for (const button of table.querySelectorAll('button[data-column]')) {
  button.addEventListener('click', () => sortBy(button));
}
applyFilter();
