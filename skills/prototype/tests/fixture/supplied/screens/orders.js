P.screen({id: 'orders', title: 'Orders', route: '/orders', home: true, roles: ['clerk', 'manager'], reqs: ['ORD-01', 'ORD-02'],
  nav: {group: 'Work', label: 'Orders'},
  render() {
    const rows = P.store.get('orders').map(o => `<tr><td><a href="#/orders/${o.id}">${P.esc(o.customer)}</a></td><td>${o.total}</td><td><span class="pill">${o.status}</span></td>
      <td>${o.status === 'open' ? `<button class="btn" data-act="approve" data-id="${o.id}">Approve</button>` : ''}</td></tr>`).join('');
    return `<h1>Orders</h1><table><tr><th>Customer</th><th>Total</th><th>Status</th><th></th></tr>${rows}</table><button class="btn secondary">Export</button>`;
  },
  actions: {approve(d) { P.store.update('orders', d.id, {status: 'approved'}); P.store.log('Approved order ' + d.id); P.toast('Order approved'); }}});
P.screen({id: 'order', title: 'Order', route: '/orders/:id', roles: ['clerk', 'manager'], reqs: ['ORD-01'],
  render(p) { const o = P.store.find('orders', p.id); if (!o) return '<div class="state"><h2>Order not found</h2></div>';
    return `<h1>${P.esc(o.customer)}</h1><p>Total ${o.total}</p><a href="#/orders">Back to orders</a> <a href="#/nowhere">Broken link</a>`; }});
