from PyQt5 import QtCore as C,QtWidgets as W,QtGui as G
from test_multi_preview import app,view,settle
from fiberstudio.adaptive import AutoTable,AutoView


def test_columns(app):
    for table in (AutoTable(),AutoView()):
        for step in range(2):
            if isinstance(table,AutoView):
                model=G.QStandardItemModel(1,2,table)
                table.setModel(model)
                item=G.QStandardItem
            else:
                table.clear()
                table.setColumnCount(2)
                table.setRowCount(1)
                model=table
                item=W.QTableWidgetItem
            model.setHorizontalHeaderLabels(['ID','Signal'])
            model.setItem(0,1,item('long channel name '*3))
            table.show()
            settle(app)
            if not step:
                assert table.columnWidth(1)>table.columnWidth(0)
                table.horizontalHeader().resizeSection(1,143)
            else:
                assert table.columnWidth(1)==143
        table.close()


def test_file_heights(view,app):
    w,pre,_,errors=view
    w.resize(1460,1040)
    for mode in ('pretreat','trials','files'):
        w.set_project_mode(mode)
        owner=pre if mode=='pretreat' else w
        panel=owner.file_panel
        panel.set_expanded(True)
        items=owner.files if owner==pre else w.file_list
        settle(app)
        sizes=[]
        with C.QSignalBlocker(items):
            for n in (0,1,3,40,1):
                items.clear()
                items.addItems([str(i) for i in range(n)])
                settle(app)
                print(mode,n,panel.height(),items.height(),items.maximumHeight(),panel.content_area.verticalScrollBar().maximum(),flush=True)
                sizes.append(panel.height())
                if n==40:assert items.verticalScrollBar().maximum()>0
            assert sizes[0]<sizes[1]<sizes[2]<=sizes[3]
            assert sizes[-1]==sizes[1]
    assert not errors

