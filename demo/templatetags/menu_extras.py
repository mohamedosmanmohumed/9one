"""Template tags/filters for rendering menu art and prices server-side."""
from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

money = register.filter('money', lambda n: f'${n / 100:,.2f}')
usd = register.filter('usd', lambda n: f'{n / 100:.2f}')


@register.filter
def hour_text(n):
    return f'{n % 12 or 12} {"am" if n % 24 < 12 else "pm"}'


@register.filter
def hours_text(branch):
    ht = hour_text
    return (f'Sat to Wed {ht(branch.open_hour)} to {ht(branch.close_hour)}, '
            f'Thu and Fri {ht(branch.open_hour)} to {ht(branch.late_hour)}')


_SHAPES = {
    'cup': '<ellipse cx="150" cy="166" rx="92" ry="13" fill="#F4EFE4"/><path d="M207 92q38-2 34 24t-42 27" fill="none" stroke="#F4EFE4" stroke-width="12"/><path d="M85 78h130q-3 84-65 86-62-2-65-86Z" fill="#F4EFE4"/><ellipse cx="150" cy="78" rx="65" ry="15" fill="#F4EFE4"/><ellipse cx="150" cy="79" rx="57" ry="11" fill="{c}"/><path d="M150 72c22 0 22 12 0 13-22-1-22-13 0-13Z" fill="#F7E9CF" opacity=".85"/>',
    'glass': '<path d="M167 74l30-56" stroke="#C5A049" stroke-width="8" stroke-linecap="round"/><path d="M105 46h90l-12 122q-1 7-9 7h-48q-8 0-9-7Z" fill="#fff" opacity=".28"/><path d="M110 74h80l-10 93q-1 4-5 4h-50q-4 0-5-4Z" fill="{c}"/><g fill="#fff" opacity=".4"><rect x="120" y="80" width="26" height="26" rx="5" transform="rotate(-12 133 93)"/><rect x="152" y="94" width="24" height="24" rx="5" transform="rotate(14 164 106)"/><rect x="128" y="118" width="22" height="22" rx="5" transform="rotate(8 139 129)"/></g><path d="M105 46h90" stroke="#fff" stroke-width="4" opacity=".8"/>',
    'demi': '<ellipse cx="150" cy="158" rx="70" ry="11" fill="#F4EFE4"/><path d="M188 110q28-1 24 17t-31 18" fill="none" stroke="#F4EFE4" stroke-width="9"/><path d="M106 98h88q-3 56-44 58-41-2-44-58Z" fill="#F4EFE4"/><ellipse cx="150" cy="98" rx="44" ry="11" fill="#F4EFE4"/><ellipse cx="150" cy="99" rx="37" ry="7" fill="{c}"/>',
    'croissant': '<ellipse cx="150" cy="150" rx="108" ry="18" fill="#F4EFE4"/><path d="M55 145q4-62 62-78 33-12 66 0 58 16 62 78-22 6-38-16-24 20-57 20t-57-20q-16 22-38 16Z" fill="{c}"/><path d="M93 82q-6 30 0 47M121 67q-12 40-5 80M179 67q12 40 5 80M207 82q6 30 0 47" fill="none" stroke="#8F5A24" stroke-width="5" stroke-linecap="round"/>',
    'roll': '<ellipse cx="150" cy="150" rx="100" ry="20" fill="#F4EFE4"/><ellipse cx="150" cy="112" rx="72" ry="52" fill="{c}"/><path d="M150 112q14-4 10 8t-24 5q-18-14 6-27t46 3q22 22-10 39t-66 0q-32-26-2-52t80-13" fill="none" stroke="#6F4019" stroke-width="7" stroke-linecap="round"/><path d="M98 92q22 16 34-6t36 0q14 22 40 6" fill="none" stroke="#FBF3E2" stroke-width="8" stroke-linecap="round"/>',
    'cake': '<ellipse cx="150" cy="160" rx="100" ry="15" fill="#F4EFE4"/><path d="M80 100l130-32 14 26v62H80Z" fill="#E8D7A6"/><path d="M80 100l130-32 14 26-144 26Z" fill="{c}"/><path d="M80 138l144-10v12L80 150Z" fill="{c}"/><g fill="#5F7A33"><circle cx="140" cy="94" r="5"/><circle cx="170" cy="85" r="6"/><circle cx="197" cy="90" r="4"/></g>',
    'cookie': '<ellipse cx="150" cy="158" rx="96" ry="14" fill="#F4EFE4"/><circle cx="150" cy="102" r="62" fill="{c}"/><g fill="#5A2F17"><circle cx="126" cy="80" r="9"/><circle cx="172" cy="90" r="11"/><circle cx="135" cy="125" r="10"/><circle cx="178" cy="128" r="7"/><circle cx="150" cy="103" r="6"/></g>',
    'plate': '<ellipse cx="150" cy="160" rx="105" ry="16" fill="#F4EFE4"/><ellipse cx="150" cy="150" rx="86" ry="24" fill="#fff"/><ellipse cx="150" cy="146" rx="62" ry="16" fill="{c}"/><path d="M110 138q10-10 24-4M140 132q14-8 26 2M168 136q12-4 18 6" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".7"/>',
    'burger': '<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M60 150h180q-6-34-40-44l-4-18q-46-12-92 0l-4 18q-34 10-40 44Z" fill="{c}"/><path d="M62 128q44-14 88-2t88 2q-40 12-88 10t-88-10Z" fill="#7A4A22"/><path d="M70 108h160q4 8-2 12H72q-6-4-2-12Z" fill="#F2C14E"/><g fill="#5F7A33"><circle cx="120" cy="96" r="4"/><circle cx="160" cy="92" r="4"/><circle cx="182" cy="100" r="4"/></g>',
    'pizza': '<ellipse cx="150" cy="160" rx="100" ry="14" fill="#F4EFE4"/><path d="M150 62a88 88 0 0 1 76 44L96 178A88 88 0 0 1 150 62Z" fill="#E8B04B"/><path d="M150 62a88 88 0 0 1 76 44L150 150Z" fill="#D89A3E"/><circle cx="160" cy="110" r="13" fill="#C0392B"/><circle cx="140" cy="140" r="11" fill="#C0392B"/><circle cx="176" cy="132" r="10" fill="#C0392B"/><g fill="#5F7A33"><circle cx="150" cy="86" r="5"/><circle cx="128" cy="116" r="5"/><circle cx="168" cy="152" r="5"/></g>',
    'salad': '<ellipse cx="150" cy="160" rx="100" ry="14" fill="#F4EFE4"/><path d="M70 118h160q-4 44-42 52H112q-38-8-42-52Z" fill="#fff"/><g><ellipse cx="120" cy="112" rx="20" ry="9" fill="#5F7A33" transform="rotate(-14 120 112)"/><ellipse cx="152" cy="106" rx="22" ry="10" fill="#7A9A44" transform="rotate(8 152 106)"/><ellipse cx="180" cy="116" rx="18" ry="8" fill="#5F7A33" transform="rotate(20 180 116)"/><circle cx="140" cy="118" r="7" fill="#C0392B"/><circle cx="170" cy="112" r="6" fill="#E8A13C"/></g>',
    'soup': '<ellipse cx="150" cy="162" rx="98" ry="13" fill="#F4EFE4"/><path d="M76 108h148v44q0 18-20 20H96q-20-2-20-20Z" fill="#fff"/><ellipse cx="150" cy="108" rx="74" ry="14" fill="{c}"/><path d="M120 100q10-12 22-2M160 96q12-10 20 2" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".8"/><path d="M196 96h14a8 8 0 0 1 0 16h-12" fill="none" stroke="#fff" stroke-width="7"/>',
    'sandwich': '<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M70 92l80 34 80-34v44q0 10-10 10H80q-10 0-10-10Z" fill="#E8C07A"/><path d="M76 104l74 30 74-30v-8L150 128 76 96Z" fill="#8A5A34"/><path d="M96 138h108q4 4 0 8H96q-4-4 0-8Z" fill="#5F7A33"/><path d="M104 146h92" stroke="#C0392B" stroke-width="6" stroke-linecap="round"/>',
    'wrap': '<ellipse cx="150" cy="162" rx="100" ry="13" fill="#F4EFE4"/><path d="M70 118q40-30 80-8t80 8q-30 26-80 24t-80-24Z" fill="#E8C07A"/><path d="M92 112q30-18 58-4t58 6" fill="none" stroke="#8A5A34" stroke-width="6" stroke-linecap="round"/><circle cx="130" cy="122" r="6" fill="#5F7A33"/><circle cx="165" cy="118" r="6" fill="#C0392B"/>',
}

_BGS = {
    'Hot Coffee': '#395736', 'Iced Coffee': '#4A6F46', 'Espresso': '#2A4128',
    'Pastries': '#54704A', 'Tea & Cold Drinks': '#3F6148',
    'Breakfast': '#4A5D3A', 'Sweet Breakfast': '#6B5636', 'Hot Tea': '#3F6148',
    'Iced Tea': '#4A6F46', 'Hibiscus': '#5C3A4A', 'Cakes & Croissants': '#6B5636',
    'Mojitos': '#3E5C46', 'Signature Refreshers': '#4A6F46', 'Fresh Juice': '#54704A',
    'Main Course': '#3E4A34', 'Burgers': '#54402C', 'Sandwiches & Wraps': '#5A4A2E',
    'Pasta': '#54402C', 'Salads': '#3E5C3A', 'Pizza': '#6B3A2E',
    'Side Sauces & Dressings': '#54402C', 'Soups': '#4A5D3A',
}


STAFF_ICONS = {
    'overview': 'M4 20V10M10 20V4M16 20v-7M22 20H2',
    'order': 'M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11',
    'orders': 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
    'register': 'M3 7h18v10H3zM3 7l2-3h14l2 3M12 11a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Z',
    'expenses': 'M12 3v18M17 7.5H9.5a3 3 0 0 0 0 6h5a3 3 0 0 1 0 6H6',
    'income': 'M3 17l6-6 4 4 8-8M15 7h6v6',
    'menu': 'M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h1.5a2.5 2.5 0 0 1 0 5H16M8 3v3M12 3v3',
    'inventory': 'M21 8l-9-5-9 5v8l9 5 9-5V8zM3 8l9 5 9-5M12 13v8',
    'assets': 'M14.7 6.3l-1.4-1.4a2 2 0 0 0-2.8 0l-8.5 8.5a2 2 0 0 0 0 2.8l1.4 1.4a2 2 0 0 0 2.8 0l8.5-8.5a2 2 0 0 0 0-2.8zM16 12l5 5M21 12l-5 5',
    'team': 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM2 21a7 7 0 0 1 14 0M16 4a4 4 0 0 1 0 7M18 14a7 7 0 0 1 4 7',
    'branches': 'M3 21h18M5 21V8l7-5 7 5v13M9 21v-5h6v5',
}


@register.simple_tag
def staff_icon(name):
    return STAFF_ICONS.get(name, '')


@register.simple_tag
def menu_art(item):
    """Inline SVG illustration for a menu item (same shapes as the old JS)."""
    from django.utils.html import escape
    thumb = getattr(item, 'thumbnail', None)
    if thumb:
        return format_html(
            '<img src="{}" alt="" loading="lazy" class="h-full w-full object-cover">',
            thumb.url)
    if getattr(item, 'image', ''):
        return format_html(
            '<img src="{}" alt="" loading="lazy" class="h-full w-full object-cover">',
            item.image)
    c = item.color or '#B9854F'
    shape = _SHAPES.get(item.art, _SHAPES['cup']).format(c=c)
    bg = _BGS.get(item.category, '#395736')
    return mark_safe(
        f'<svg viewBox="0 0 300 200" class="h-full w-full" role="img" '
        f'aria-label="Illustration of {escape(item.name)}" preserveAspectRatio="xMidYMid slice">'
        f'<rect width="300" height="200" fill="{bg}"/>'
        f'<circle cx="150" cy="105" r="88" fill="#fff" opacity=".07"/>{shape}</svg>')
