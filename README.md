# Lưu trữ văn bản eGov Phú Thọ

**[Tải EXE Windows x64 v4.6.0](https://github.com/haiquannguyen92/T-i-v-n-b-n/releases/download/v4.6.0/eGov-PhuTho-4.6.0-x64.exe)** · [Ghi chú phát hành](https://github.com/haiquannguyen92/T-i-v-n-b-n/releases/tag/v4.6.0)

Bản EXE chạy trên Windows 10/11 x64 có Microsoft Edge, không cần cài Python. Tệp chưa ký số. Chọn thư mục lưu có quyền ghi trên máy trước khi tải.

Ứng dụng Windows 10/11 dùng Python 3.11+, PySide6, Playwright và SQLite. Hỗ trợ VB đi, VB đến hoặc cả hai lần lượt trong cùng phiên đăng nhập.

## Bản 4.6.0 • Chọn sổ đến và tải từ cột 4

**Tệp cùng lúc** cho phép chọn từ 1 đến 3, mặc định 3. Áp dụng cho cả VB đi và VB đến, kể cả khi tải bổ sung, tiếp tục hoặc tải lại mục lỗi. Phần mềm lần lượt kích hoạt từng nút tải để xác định đúng tệp. Edge có thể truyền đồng thời tối đa 3 tệp trong cùng một nhóm. Tệp nhỏ có thể đã tải xong trước khi Edge báo bắt đầu. Tab xem PDF riêng được xử lý từng tab. Các văn bản vẫn được duyệt tuần tự, giữ nguyên quy tắc chỉ lưu sau khi đủ tệp.

1. Chọn **Chỉ Văn bản đến** và năm tra cứu. Chọn **Tất cả** hoặc tên sổ trong danh sách. Có thể nhập tên sổ khác. Sau khi đăng nhập, bấm **Lấy sổ từ eGov** để cập nhật danh sách theo năm và quyền của tài khoản. Đổi năm sẽ đưa lựa chọn về **Tất cả**.
2. Tệp chính được mở từ biểu tượng ở cột 4 trước. Khi một PDF mở trong tab riêng, phần mềm thử nút tải trên thanh công cụ. Nếu Edge ẩn nút, phần mềm lưu PDF gốc từ liên kết của trình xem, sau đó đóng riêng tab PDF. Tên được lấy từ đường dẫn PDF, bỏ tham số truy cập.
3. Nếu cột 4 mở bảng nhiều tệp, phần mềm tải theo từng dòng như trước. Nếu cần tệp phụ hoặc văn bản liên quan, phần mềm mở Trích yếu và chỉ tải phần còn lại. Xem cảnh báo trong báo cáo nếu thiếu tên tệp phụ. Trích yếu cũng là cách dự phòng khi không mở được cột 4.
4. Để thử một số đến, chọn **Danh sách số**, nhập số cần tìm và bấm **Bắt đầu tải**. Chọn **Kiểm tra và tải bổ sung** để tránh lưu lại tệp đã có.

## Bản 4.5.4 • Giữ bảng tra cứu khi mở PDF

Khi nút tải mở đường dẫn xem PDF của eGov ngay trên tab đang dùng, phần mềm giữ nguyên bảng tệp và lấy bản PDF theo liên kết đó. Phần mềm cũng nhận biết khung xem PDF trong hộp thoại. Nếu mất bảng sau lỗi, phần mềm tra lại với bộ lọc cũ và đối chiếu danh sách trên đúng trang trước khi tiếp tục. Nếu danh sách thay đổi, phiên tải sẽ tạm dừng.

Khi một tệp không tải được, phần mềm vẫn ghi lỗi cho cả văn bản và giữ tệp tạm trong failed_staging. Dùng chế độ **Kiểm tra và tải bổ sung** với đúng thư mục gốc để thử lại. Không chạy đồng thời với bản cũ.

## Bản 4.5.3 • Lưu từ trình xem PDF

Khi nút tải mở tab PDF hoặc tải lỗi, phần mềm thử lưu tệp gốc từ liên kết xem của cùng dòng bằng phiên Edge đang dùng. Áp dụng cho cả VB đến và VB đi, kể cả khi tải bổ sung. Không cần bấm biểu tượng đĩa mềm. Nhật ký ghi “Đã lưu PDF gốc” khi lưu thành công vào thư mục tạm. Xem kết quả của cả văn bản để biết tệp đã được chuyển vào thư mục đích hay chưa.

Phần mềm chỉ chấp nhận PDF có dấu hiệu đầu và cuối tệp hợp lệ. Nếu địa chỉ xem hết hạn, không có liên kết PDF phù hợp hoặc máy chủ chỉ trả một phần dữ liệu, phần mềm không coi bản xem đó là tệp đã tải đủ. Phần mềm giữ nguyên tên tệp đã đối chiếu, thư mục lưu và quy tắc tự đóng tab phụ.

## Bản 4.5.2 • Tự đóng tab tải tệp

- Tự đóng tab phụ phát sinh từ nút tải, kể cả khi tải lỗi. Giữ tab tra cứu, các tab mở sẵn và hồ sơ đăng nhập. Nếu tab tra cứu bị đóng giữa lúc tải, mở lại trình duyệt và chọn **Tiếp tục**.
- Khi chưa mở được bảng tệp VB đến, đổi giữa Trích yếu và biểu tượng ở cột 4. Nếu thông tin văn bản không khớp, dừng xử lý dòng đó. Nếu chỉ lấy được tệp chính, xem cảnh báo trong báo cáo và kiểm tra lại tệp liên quan.
- Đọc thêm tên đầy đủ từ chú thích trên bảng. Khi không xác định được tên, chế độ bổ sung vẫn báo lỗi để tránh tải trùng.
- Chờ ổ đích cập nhật dung lượng sau khi ghi. Nếu vẫn thiếu dữ liệu, xem thông báo tên tệp và kiểm tra kết nối ổ đồng bộ.

Để xử lý lỗi của phiên trước, dùng cùng tài khoản Windows, thư mục gốc và trường ngày. Chọn **Kiểm tra và tải bổ sung** và tải lại các văn bản lỗi. Nếu cần rà soát cả các dòng chỉ có cảnh báo, chạy lại theo khoảng ngày. Đóng phiên cũ trước khi mở EXE mới. Bản Windows x64 cần Microsoft Edge và không cần cài Python.

Đóng gói từ mã nguồn trên Windows với Python 3.12 x64 trong môi trường ảo

```powershell
python -m pip install -r requirements.txt PyInstaller==6.22.3
python -m PyInstaller --onefile --windowed --noupx --name eGov-PhuTho-4.6.0-x64 --version-file version460.txt --add-data "config/egov_selectors.json;config" --collect-all playwright --exclude-module pytest --exclude-module tkinter desktop451.py
```

## Bản 4.5.1 • Sửa chuyển trang VB đến

Phần mềm nhận diện trang theo mục đang chọn trong thanh phân trang. Dấu chấm và khoảng trắng ở cuối ký hiệu VB đến được bỏ khi tạo tên thư mục trên Windows. Báo cáo vẫn ghi ký hiệu gốc.

Nếu lần trước dừng sau trang 1 và có văn bản bị lỗi, chọn **Kiểm tra và tải bổ sung** rồi bắt đầu lại từ trang 1 với cùng thư mục gốc và bộ lọc để rà soát cả văn bản bị lỗi.

## Bản 4.5 • Tải văn bản đến

1. Chọn **Chỉ Văn bản đến**, chọn năm của sổ đến và để **Sổ văn bản** là **Tất cả** hoặc nhập tên sổ trên eGov.
2. Lần đầu nên chọn **Ngày đến**, một khoảng ngắn có kết quả và trang đầu đến trang cuối đều bằng 1. Mở trình duyệt, đăng nhập rồi bấm **Bắt đầu tải**. Kiểm tra báo cáo và thư mục đã chọn trước khi mở rộng phạm vi.
3. Phần mềm mở **Xem file đính kèm** ở cột thứ tư và tải từng dòng trong bảng tệp. Khi bật tệp phụ, có văn bản liên quan hoặc thiếu biểu tượng, phần mềm mở **Trích yếu**, đối chiếu thông tin trong tab chi tiết rồi dùng **Xem**. Tab chi tiết tự đóng sau khi xử lý. Xem cảnh báo trong báo cáo nếu không tìm thấy nút tải tệp phụ.
4. Trang tra cứu chỉ có bộ lọc **Ngày đến**. Nếu chọn **Ngày ban hành**, phần mềm tra cả năm của sổ đến và lọc ngày ban hành trên từng dòng. Giới hạn trang áp dụng cho kết quả gốc của eGov nên một trang có thể không có dòng phù hợp. Để rà soát hết, duyệt mọi trang và chọn thêm năm tiếp nhận khác nếu cần. Thư mục vẫn theo trường ngày đã chọn.

## Bản 4.4 • Kiểm tra và tải bổ sung

Ở hàng đầu, ngay cạnh loại văn bản, chọn **Kiểm tra và tải bổ sung**. Chọn thư mục gốc đang sử dụng, đặt bộ lọc như lần tải trước rồi bấm **Mở trình duyệt** và **Bắt đầu tải** sau khi đăng nhập. Với VB đến, giữ cùng trường ngày và bật tệp phụ nếu muốn rà soát cả tệp phụ. **Tiếp tục** dùng lại chế độ của phiên đang dở. Muốn đổi chế độ, bắt đầu phiên mới.

- **Tải thông thường** vẫn là mặc định, bỏ qua thư mục đã có tệp hoàn chỉnh.
- **Kiểm tra và tải bổ sung** mở từng văn bản, so tên tệp đầy đủ kể cả đuôi, không phân biệt chữ hoa/thường. Chỉ tải những tên còn thiếu, kể cả bản ký và tệp liên quan khi đọc được danh sách. Không xóa, đổi tên hoặc di chuyển tệp có sẵn. Tệp không thuộc danh sách eGov cũng được giữ nguyên.
- Ví dụ, nếu đã có 4 trong 9 tệp thì ứng dụng tải thêm 5 vào cùng thư mục. Bộ đếm Đã lưu chỉ tính 5 tệp mới. Nếu đã đủ thì ghi Bỏ qua. Nhật ký và CSV cho biết số tên đã đối chiếu, đã có và bổ sung.
- So khớp theo tên không phát hiện nội dung mới cùng tên hoặc tệp hỏng vẫn có dung lượng. Tệp 0 byte trùng tên được giữ nguyên và báo lỗi. Nếu tên trên web không đọc được, phần mềm dừng mục đó để tránh tải trùng. Nếu không mở được Trích yếu, hãy xem cảnh báo trong CSV vì chỉ đối chiếu được tệp chính.
- Tệp bổ sung được kiểm tra cả nhóm trước khi đưa vào thư mục. Nếu lỗi, kiểm tra vùng failed_staging. Khi thử lại mục lỗi, ứng dụng giữ chế độ bổ sung của mục đó.

## Tải tệp ở tab Chi tiết

Bổ sung cách tải từ tab Chi tiết văn bản đi. Khi có thông tin ở cột Phúc đáp cho VB, phần mềm bấm Trích yếu, kiểm tra số ký hiệu và ngày ban hành, tải từng tệp ở hai mục **Văn bản** và **Danh sách văn bản liên quan**, bỏ qua Quá trình xử lý. Tab chi tiết do phần mềm mở được đóng sau khi xử lý. Tab tra cứu vẫn giữ nguyên trang. Nếu không có phúc đáp, ứng dụng tiếp tục dùng biểu tượng tệp ở cột 4.

Cả hai nhóm tệp cùng nằm trong thư mục theo ngày ban hành và số ký hiệu như trước. Không có thư mục con mới.

Đã đối chiếu giao diện danh sách và chi tiết VB đến trên eGov. Kiểm thử tải bằng dữ liệu mô phỏng trên Edge. Chưa tải tài liệu thật hoặc xác minh các nhóm tệp phụ trên hồ sơ thật.

Nếu đang mở bản cũ, đóng ứng dụng và mở lại **run.bat**. Chọn **Mở trình duyệt**, đăng nhập nếu cần rồi chọn **Tiếp tục** để dùng lại bộ lọc và dòng đang dở. Nếu muốn thử riêng một ngày, chọn **Bắt đầu tải** cho phiên mới. Phần mềm đợi kết quả ổn định, không bắt buộc mọi kết nối nền phải đóng khi bảng đã cập nhật. Thời gian chờ riêng cho bảng mặc định là 60 giây, chỉnh ở `vbdi.result_timeout_ms` trong cấu hình. Nếu không xác nhận được dữ liệu mới, ứng dụng dừng để tránh tải nhầm.

## Thử VB đi lần đầu

1. Mở **run.bat**, chọn **Chỉ Văn bản đi** và tra một số được phép tải vào thư mục thử còn trống. Mở trình duyệt, đăng nhập rồi bấm **Bắt đầu tải**.
2. Nếu không nhận diện được biểu tượng tệp, phần mềm đưa Edge lên trước và đánh dấu một dòng bằng viền xanh. Trong vòng hai phút, chỉ bấm biểu tượng mở **danh sách tệp** ở đúng dòng đó. Để phần mềm tải và đóng hộp thoại. Khi xác nhận đúng hộp Văn bản, phần mềm nhớ vị trí và lớp biểu tượng trong lượt chạy này. Nếu bấm nhầm dòng hoặc hết giờ, bấm **Tiếp tục** để thử lại.
3. Kiểm tra thư mục đích và CSV trước khi tải cả tháng. Khi cổng không mở được popup Trích yếu, ứng dụng lưu các tệp chính kèm cảnh báo. Hãy kiểm tra riêng tệp liên quan của các mục này. Không cần chụp DOM trước khi thử tải.

## Cài và mở

1. Cài Python 64-bit từ 3.11 trở lên và Microsoft Edge. Máy đã kiểm thử dùng Python 3.12.10. Có thể dùng `py` hoặc `python` từ dòng lệnh.
2. Nhấp đúp **setup.bat** khi cài mới. Cần mạng để cài thư viện. Môi trường riêng ở `%LOCALAPPDATA%\PhuThoEGov\venv`. Máy vừa bàn giao đã có môi trường này.
3. Nhấp đúp **run.bat**. Nếu thiếu môi trường, tệp sẽ gọi cài đặt. Chỉ chạy một bản ứng dụng trong mỗi tài khoản Windows.
4. Mặc định dùng Edge, có cửa sổ, hồ sơ riêng giữ phiên. Nếu muốn Chromium, đặt `channel` thành chuỗi rỗng rồi chạy trong PowerShell ở thư mục dự án:

```powershell
& "$env:LOCALAPPDATA\PhuThoEGov\venv\Scripts\python.exe" -m playwright install chromium
```

## Chụp mẫu giao diện

Nhấp đúp **inspect.bat**, chọn 1 cho VB đi hoặc 2 cho VB đến. Có thể chạy từng lệnh tương đương trong PowerShell:

```powershell
$py = "$env:LOCALAPPDATA\PhuThoEGov\venv\Scripts\python.exe"
& $py tools\inspect_egov_dom.py --type vbdi
& $py tools\inspect_egov_dom.py --type vbden
```

1. Tự đăng nhập trong Edge và giải CAPTCHA nếu được yêu cầu. Công cụ dùng hồ sơ `inspect-profile` riêng. Nếu đường dẫn mở đầu chưa đúng, vào mục tra cứu qua menu. Công cụ tìm trong các tab eGov của cửa sổ do nó mở. Nếu có nhiều tab phù hợp, gõ `y` khi thấy đúng tab.
2. Tra thử một hồ sơ được phép xem, tốt nhất có văn bản liên quan. Đợi bảng hiện ít nhất một dòng dữ liệu và thanh phân trang. Quay về cửa sổ lệnh, nhấn Enter. Nếu công cụ chưa thấy dòng dữ liệu, kiểm tra trang rồi nhấn Enter để thử lại.
3. Mở chi tiết có danh sách tệp. Nếu đang xem nội dung PDF, đóng khung xem trước bằng dấu ×. Nhấn Enter lần nữa ở cửa sổ lệnh. Đóng hộp tệp rồi mở popup **Trích yếu**, nhấn Enter lần cuối. Gõ `q` nếu cần kết thúc sớm. Mỗi bước được chấp nhận sẽ lưu ngay vào cùng tệp. Kiểm tra thông báo **Đã chụp 3/3 bước**.
4. Tệp đầu tiên là `dom_snapshot_vbdi.json` hoặc `dom_snapshot_vbden.json` ở thư mục chạy lệnh. Các lần sau thêm `_v2`, `_v3`… để giữ bản trước. Công cụ chỉ lấy cấu trúc, lớp/ID kỹ thuật và nhãn cố định, gồm frame cùng nguồn và shadow DOM mở. Bỏ URL, giá trị, văn bản tự do, tên tệp, mật khẩu, input ẩn. Chỉ lấy tối đa ba dòng mẫu mỗi thân bảng. Xem lại JSON trước khi chia sẻ. Nếu VB đến đi qua menu, cung cấp riêng phần đường dẫn sau tên miền, bỏ tham số và mã phiên.
5. Chỉ chia sẻ hai JSON đã kiểm tra. Không gửi mật khẩu, cookie, mã xác thực, hồ sơ trình duyệt, cơ sở dữ liệu hay tài liệu nội bộ.

## Tải văn bản

- Chọn đối tượng. Nếu chọn cả hai, cấu hình riêng hai thẻ. Chọn thư mục gốc đang tồn tại và có quyền ghi. Mặc định là `H:\My Drive\VB Sở Y tế`. Chỉ dùng nơi lưu và tài khoản Drive được cơ quan cho phép. Thử với một số trước khi chạy cả tháng.
- **Khoảng ngày** — Chọn năm, sổ (đúng nhãn trên hệ thống, mặc định Tất cả), nhập ngày hoặc bấm **Chọn tháng** / **Cả năm**. Năm tra cứu và ngày là các trường riêng. Khi đổi năm, bấm lại nút chọn nhanh để cập nhật ngày. Đến trang **Hết** nghĩa là duyệt đến cuối. Đặt từ trang bằng đến trang để chạy một trang. Phần mềm theo thanh phân trang, không cắt số dòng khi cổng thay đổi kích thước trang.
- **Danh sách số** — Chỉ nhập chữ số, phân cách bằng dấu phẩy, chấm phẩy hoặc khoảng trắng. Mỗi số được tra riêng, bỏ số lặp, xóa cả hai ô ngày trên web. Khớp nguyên chuỗi kể cả số 0 đầu. VB đi dùng năm ban hành. VB đến dùng cột Năm hoặc năm của ngày đến nếu cột này trống. Không tìm thấy số chính xác sẽ ghi lỗi.
- **VB đến** — Chọn Ngày đến hoặc Ngày ban hành để lọc và lưu. Tùy chọn trường ngày và thư mục gốc được ghi vào `preferences.json` cục bộ khi bấm bắt đầu. Bật tải tệp phụ khi cần.
- Bấm **Mở trình duyệt**, tự đăng nhập rồi bấm **Bắt đầu tải**. Phần mềm không nhập mật khẩu, không giải CAPTCHA. Không điều hướng hoặc đổi bộ lọc trên web khi đang tải. Chỉ tải hồ sơ được phép. Mở hồ sơ có thể làm đổi trạng thái đã đọc trên cổng.
- **Tạm dừng** có hiệu lực ở ranh giới văn bản. Nếu phiên hết hạn, đăng nhập lại. Bấm **Tiếp tục** để khôi phục truy vấn, trang, dòng và bộ đếm từ SQLite. Nếu đã đóng phần mềm, mở lại trình duyệt trước. Một văn bản đang dở sẽ được tải lại trọn nhóm. Khi thông tin dòng đang dở thay đổi, ứng dụng dừng để tránh tải nhầm. Chạy phiên mới thay điểm tiếp tục cũ sau khi xác nhận.
- **Tải lại các mục lỗi** dùng phạm vi loại VB đang chọn và thư mục gốc, tra lại theo số, năm, sổ và trường ngày đã ghi. Cảnh báo popup trên mục đã lưu không thuộc nhóm lỗi.
- **Kiểm toán thư mục** dùng bộ chọn riêng ngay bên trái nút. Kết quả theo ngày gồm số thư mục, tệp, đường dẫn rỗng, tệp 0 byte và tệp tạm. Không sửa hoặc xóa dữ liệu.
- **Mở báo cáo** mở thư mục chứa `report_YYYYMMDD_HHMMSS.csv`. Mỗi phiên hoàn thành xuất CSV UTF-8 có BOM gồm mọi dòng, kể cả cảnh báo. Nếu Excel bỏ số 0 đầu, nhập cột số dưới dạng văn bản.

## Dữ liệu và cách bảo toàn tệp

Ngày trên web quyết định đường dẫn. Ví dụ:

```text
VB đi năm 2025\Tháng 01\01\6190.SYT-BHYT&CNTT
VB đến năm 2025\Tháng 02\10\SoDen_12
VB đến năm 2025\Tháng 02\10\99.CV_SoDen_13
```

- Mỗi ký tự `/ \ : * ? " < > |` đổi thành một dấu chấm. Cắt khoảng trắng ngoài, giữ & và dấu gạch nối. Tên bị Windows cấm, kể cả tên kết thúc bằng dấu chấm, được báo lỗi.
- Khi tải thông thường, ứng dụng kiểm tra cả trang trước khi mở chi tiết. Chỉ cần một tệp hoàn chỉnh hơn 0 byte thì bỏ qua thư mục. Không tính .tmp, .crdownload, .part.
- SQLite ghi nhớ số đến sở hữu đường dẫn đầu tiên. Nếu nhập kho có sẵn từ máy khác và không có bảng ánh xạ, ứng dụng không thể suy ra chủ cũ chỉ từ tên thư mục. Nên giữ `state.db` khi chuyển máy trong phạm vi nội bộ được phép.
- Tệp chính, bản ký, tệp liên quan và tệp phụ được gom riêng từng văn bản. Nếu popup không mở được, vẫn lưu tệp chính và ghi cảnh báo. Nếu popup mở nhưng không thấy tệp, báo thiếu. Hai tệp trùng tên trong cùng một nhóm gây lỗi để tránh ghi đè. Trùng tên giữa các văn bản khác nhau được hỗ trợ.
- Khi đủ tệp, phần mềm sao chép vào thư mục tạm cạnh đích, đối chiếu số lượng và dung lượng, đổi tên cả thư mục rồi kiểm tra lại. Đây là thao tác cục bộ, không bảo đảm thời điểm đồng bộ lên đám mây. Thư mục đích chỉ có tệp tạm hoặc 0 byte được giữ nguyên và báo lỗi để kiểm tra. Nếu mất điện đột ngột, kiểm tra thêm thư mục `.egov-*` cạnh đích.
- Dữ liệu riêng nằm dưới `%LOCALAPPDATA%\PhuThoEGov`. Các thư mục `staging\<loại>\<số>` và `failed_staging\<loại>\<số>` chứa bản tải tạm và bản lỗi. Lần lỗi cũ được giữ với hậu tố riêng. Cần đủ chỗ trống trên ổ cục bộ và ổ đích. `profile` và `inspect-profile` chứa phiên trình duyệt. Bảo vệ các thư mục này như dữ liệu nội bộ. Phần mềm tắt đề nghị lưu mật khẩu trong hồ sơ riêng.

## Điều chỉnh tích hợp

- `src/core` xử lý đường dẫn, quy trình, báo cáo, SQLite, kiểm toán. `src/worker.py` giữ Playwright sync và SQLite trên một QThread. `src/egov` có adapter riêng cho hai loại.
- `config/egov_selectors.json` có hai nhóm URL và selector. URL phải dùng HTTPS trên egov.phutho.vn. `columns` là CSS tương đối từng dòng. `related_files` và `close_popup` tính từ popup.
- Với VB đi, `year` trỏ đến danh sách năm ở đầu trang, `book` chọn theo nhãn Sổ văn bản đi. `open` trỏ tới biểu tượng tệp ở cột 4, có dự phòng khi giao diện thay đổi. `assist_seconds` là thời gian chờ chọn biểu tượng nếu không xác định được. `open` và `summary` nằm trong dòng kết quả. `main` tính từ từng dòng của bảng tệp, chỉ lấy liên kết có biểu tượng tải ở cột thứ ba. `current` và `next` tính từ thanh phân trang. Khi chỉ thấy một dải trang, tổng trang hiển thị có thể tăng dần trong lúc duyệt.
- Với VB đến, `open` và `summary` nằm trong từng dòng bảng 11 cột. `main` nhận diện nút tải theo từng dòng của bảng tệp. `detail_tab` chứa đường dẫn trang chi tiết, các trường đối chiếu, nút Xem và nhóm tệp phụ. `current` và `next` tính từ thanh phân trang.
- Bộ lọc hỗ trợ input thường, ngày HTML và select theo nhãn. Nếu trang thật dùng widget tùy biến, iframe, xem trước PDF thay vì sự kiện tải hoặc hiển thị tệp theo cách khác, cần điều chỉnh thêm adapter. Trường `login` và `login_url` xác định hết phiên.
- `fallback_number` và `suffix_collision` bật tên thay thế và hậu tố cho VB đến. Khi tắt mà không xác định được đích duy nhất, ứng dụng ghi lỗi. `default_date` là `received` hoặc `issued` trước khi có tùy chọn cục bộ.
- `timeout_seconds` mặc định 300 giây mỗi tệp, `retries` mặc định 2 lần thử lại. `ui_timeout_ms` và `popup_timeout_ms` tính bằng mili giây. Playwright được cố định phiên bản vì sử dụng vòng lặp nội bộ để hủy truyền quá hạn ngay trong save_as. Kiểm tra lại bài tải chậm khi nâng phiên bản.

## Kiểm thử

Trong PowerShell tại thư mục dự án:

```powershell
& "$env:LOCALAPPDATA\PhuThoEGov\venv\Scripts\python.exe" -B -m pytest -p no:cacheprovider -q
```

Máy chủ HTTP thử nghiệm chỉ lắng nghe 127.0.0.1 với hai tuyến `/tra-cuu-vbdi-cmu` và `/tra-cuu-vbden-cmu`. Test dùng Edge headless, hồ sơ và dữ liệu tạm. Không cần đăng nhập eGov. Có kiểm thử phân trang 20 dòng, bỏ qua, popup, khôi phục phiên, tệp 0 byte, thử lại, tải chậm, tệp 50 MiB, CSV, kiểm toán, giao diện và ẩn danh DOM.
