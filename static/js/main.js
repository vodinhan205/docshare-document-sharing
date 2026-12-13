// DocShare Main JS
document.addEventListener('DOMContentLoaded', function() {
    // Tự động đóng thông báo flash sau 5 giây
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(function(alert) {
        setTimeout(function() {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            if (bsAlert) {
                bsAlert.close();
            }
        }, 5000);
    });
});
