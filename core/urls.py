from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from demo import staff_views, views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('menu/', views.menu, name='menu'),
    path('branch/', views.branch_select, name='branch_select'),
    path('favorite/<slug:slug>/', views.favorite_toggle, name='favorite_toggle'),
    path('pay/<int:number>/', views.pay, name='pay'),
    path('pay/<int:number>/feedback/', views.pay_feedback, name='pay_feedback'),
    path('order/', views.order_track, name='order_track'),

    path('staff/', staff_views.staff_index, name='staff'),
    path('staff/order/', staff_views.staff_order, name='staff_order'),
    path('staff/order/add/', staff_views.staff_order_add,
         name='staff_order_add'),
    path('staff/order/update/', staff_views.staff_order_update,
         name='staff_order_update'),
    path('staff/order/clear/', staff_views.staff_order_clear,
         name='staff_order_clear'),
    path('staff/order/submit/', staff_views.staff_order_submit,
         name='staff_order_submit'),
    path('staff/login/', staff_views.staff_login, name='staff_login'),
    path('staff/logout/', staff_views.staff_logout, name='staff_logout'),
    path('staff/overview/', staff_views.staff_overview, name='staff_overview'),
    path('staff/orders/', staff_views.staff_orders, name='staff_orders'),
    path('staff/orders/<int:number>/advance/', staff_views.staff_order_advance,
         name='staff_order_advance'),
    path('staff/orders/<int:number>/receipt/', staff_views.staff_order_receipt,
         name='staff_order_receipt'),
    path('staff/orders/<int:number>/paid/', staff_views.staff_order_paid,
         name='staff_order_paid'),
    path('staff/income/', staff_views.staff_income, name='staff_income'),
    path('staff/expenses/', staff_views.staff_expenses, name='staff_expenses'),
    path('staff/expenses/add/', staff_views.staff_expense_add,
         name='staff_expense_add'),
    path('staff/expenses/<int:expense_id>/delete/',
         staff_views.staff_expense_delete, name='staff_expense_delete'),
    path('staff/menu/', staff_views.staff_menu, name='staff_menu'),
    path('staff/menu/categories/', staff_views.staff_menu_categories,
         name='staff_menu_categories'),
    path('staff/menu/stock/', staff_views.staff_stock, name='staff_stock'),
    path('staff/inventory/', staff_views.staff_inventory,
         name='staff_inventory'),
    path('staff/assets/', staff_views.staff_assets, name='staff_assets'),
    path('staff/menu/<slug:slug>/price/', staff_views.staff_price,
         name='staff_price'),
    path('staff/menu/new/', staff_views.staff_item_new, name='staff_item_new'),
    path('staff/menu/<slug:slug>/edit/', staff_views.staff_item_edit,
         name='staff_item_edit'),
    path('staff/menu/<slug:slug>/delete/', staff_views.staff_item_delete,
         name='staff_item_delete'),
    path('staff/team/', staff_views.staff_team, name='staff_team'),
    path('staff/team/new/', staff_views.staff_member_new, name='staff_member_new'),
    path('staff/team/<int:staff_id>/', staff_views.staff_member_update,
         name='staff_member_update'),
    path('staff/team/<int:staff_id>/edit/', staff_views.staff_member_edit,
         name='staff_member_edit'),
    path('staff/team/<int:staff_id>/delete/', staff_views.staff_member_delete,
         name='staff_member_delete'),
    path('staff/branches/', staff_views.staff_branches, name='staff_branches'),
    path('staff/branches/new/', staff_views.staff_branch_save,
         name='staff_branch_new'),
    path('staff/branches/<int:branch_id>/taxes/add/',
         staff_views.staff_tax_add, name='staff_tax_add'),
    path('staff/branches/<int:branch_id>/taxes/<int:tax_id>/delete/',
         staff_views.staff_tax_delete, name='staff_tax_delete'),
    path('staff/branches/<int:branch_id>/tables/add/',
         staff_views.staff_table_add, name='staff_table_add'),
    path('staff/branches/<int:branch_id>/tables/<int:table_id>/delete/',
         staff_views.staff_table_delete, name='staff_table_delete'),
    path('staff/branches/<int:branch_id>/tables/<int:table_id>/qr/',
         staff_views.staff_table_qr, name='staff_table_qr'),
    path('staff/branches/<int:branch_id>/qr-sheet/',
         staff_views.staff_branch_qr_sheet, name='staff_branch_qr_sheet'),
    path('staff/branches/<int:branch_id>/', staff_views.staff_branch_save,
         name='staff_branch_save'),

    path('api/', include('demo.api_urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Catch-all LAST (after media in DEBUG): anything unmatched renders the
# branded 404 page instead of Django's technical debug page.
urlpatterns += [path('<path:rest>', views.page_not_found)]
