import { CustomerProfile } from '../../types';

export const DEFAULT_WAITING_ACK =
  'Dạ Tiki đã ghi nhận yêu cầu của anh/chị. Hệ thống đang kiểm tra thông tin và sẽ phản hồi trong giây lát ạ.';

export const MOCK_CUSTOMERS: CustomerProfile[] = [
  {
    id: 'CUST-1100',
    name: 'Lê Văn Sơn',
    phone: '0998.708.581',
    assignedStaffId: 'staff-01',
    orderId: 'ORD-1100',
    orderStatus: 'Đã giao hàng (DELIVERED)',
  },
  {
    id: 'CUST-1002',
    name: 'Phan Văn An',
    phone: '0974.716.127',
    assignedStaffId: 'staff-02',
    orderId: 'ORD-1002',
    orderStatus: 'Đang vận chuyển (SHIPPING)',
  },
  {
    id: 'CUST-1001',
    name: 'Bùi Thị An',
    phone: '0938.242.854',
    assignedStaffId: 'staff-01',
    orderId: 'ORD-1001',
    orderStatus: 'Chờ giao hàng (PROCESSING)',
  },
  {
    id: 'CUST-1003',
    name: 'Vũ Thanh Linh',
    phone: '0999.532.448',
    assignedStaffId: 'staff-03',
    orderId: 'ORD-1003',
    orderStatus: 'Đã hủy đơn (CANCELLED)',
  },
];
